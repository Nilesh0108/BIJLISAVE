import json
import os
from datetime import datetime, timezone
from flask import Blueprint, current_app, jsonify, render_template, request
from werkzeug.utils import secure_filename

from database.db import execute_write, query_all, query_one
from models.meter import list_meters
from models.reading import bulk_insert_readings
from services.audit_service import log_audit
from services.auth_service import get_current_user, roles_required
from services.data_cleaner import clean_readings_dataframe
from services.data_validator import load_tabular_file, validate_dataset

upload_bp = Blueprint("upload", __name__)


def _allowed_file(filename: str) -> bool:
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in current_app.config["ALLOWED_EXTENSIONS"]


@upload_bp.route("/upload", methods=["GET"])
@roles_required("admin")
def upload_page():
    batches = query_all(
        """
        SELECT b.*, u.name AS uploaded_by_name
        FROM upload_batches b
        JOIN users u ON b.uploaded_by = u.user_id
        ORDER BY b.batch_id DESC
        LIMIT 30
        """
    )
    return render_template("upload.html", batches=batches)


@upload_bp.route("/api/v1/data/upload", methods=["POST"])
@roles_required("admin")
def api_upload():
    user = get_current_user()
    if "file" not in request.files:
        return jsonify({"success": False, "error": "No file part in request"}), 400
    file = request.files["file"]
    if not file or not file.filename:
        return jsonify({"success": False, "error": "No file selected"}), 400
    if not _allowed_file(file.filename):
        return jsonify({"success": False, "error": "Unsupported file type. Only CSV and XLSX are allowed."}), 400

    os.makedirs(current_app.config["UPLOAD_FOLDER"], exist_ok=True)
    ts_prefix = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    safe_name = f"{ts_prefix}_{secure_filename(file.filename)}"
    saved_path = os.path.join(current_app.config["UPLOAD_FOLDER"], safe_name)
    file.save(saved_path)

    try:
        df = load_tabular_file(saved_path)
    except Exception as exc:
        return jsonify({"success": False, "error": f"Failed to parse file: {exc}"}), 400

    meters = list_meters()
    known_codes = [m["meter_code"] for m in meters]
    report = validate_dataset(df, known_meter_codes=known_codes)

    status = "validated" if report["is_valid"] else "failed"
    batch_id = execute_write(
        """
        INSERT INTO upload_batches
        (uploaded_by, filename, total_records, valid_records, invalid_records, processing_status, validation_report)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user["user_id"],
            safe_name,
            report["total_records"],
            report["valid_records"],
            report["invalid_records"],
            status,
            json.dumps(report),
        ),
    )

    log_audit(
        user["user_id"],
        "UPLOAD_DATASET",
        "upload_batch",
        batch_id,
        f"Uploaded {safe_name}: {report['valid_records']}/{report['total_records']} valid",
    )

    preview = df.head(15).fillna("").to_dict(orient="records") if not df.empty else []
    return jsonify({
        "success": True,
        "batch_id": batch_id,
        "filename": safe_name,
        "validation": report,
        "preview": preview,
    }), 201


@upload_bp.route("/api/v1/data/uploads", methods=["GET"])
@roles_required("admin")
def api_list_uploads():
    batches = query_all(
        """
        SELECT b.*, u.name AS uploaded_by_name
        FROM upload_batches b
        JOIN users u ON b.uploaded_by = u.user_id
        ORDER BY b.batch_id DESC
        """
    )
    return jsonify({"success": True, "data": batches})


@upload_bp.route("/api/v1/data/preview/<int:batch_id>", methods=["GET"])
@roles_required("admin")
def api_preview_batch(batch_id):
    batch = query_one("SELECT * FROM upload_batches WHERE batch_id = ?", (batch_id,))
    if not batch:
        return jsonify({"success": False, "error": "Batch not found"}), 404

    file_path = os.path.join(current_app.config["UPLOAD_FOLDER"], batch["filename"])
    if not os.path.exists(file_path):
        return jsonify({"success": False, "error": "Raw file no longer present on disk"}), 404

    df = load_tabular_file(file_path)
    return jsonify({
        "success": True,
        "batch": batch,
        "columns": list(df.columns),
        "preview": df.head(20).fillna("").to_dict(orient="records"),
    })


@upload_bp.route("/api/v1/data/process/<int:batch_id>", methods=["POST"])
@roles_required("admin")
def api_process_batch(batch_id):
    user = get_current_user()
    batch = query_one("SELECT * FROM upload_batches WHERE batch_id = ?", (batch_id,))
    if not batch:
        return jsonify({"success": False, "error": "Batch not found"}), 404

    file_path = os.path.join(current_app.config["UPLOAD_FOLDER"], batch["filename"])
    if not os.path.exists(file_path):
        return jsonify({"success": False, "error": "Raw dataset file missing"}), 404

    df = load_tabular_file(file_path)
    meters = list_meters()
    code_to_id = {m["meter_code"]: m["meter_id"] for m in meters}

    cleaned_df, summary = clean_readings_dataframe(df, known_meter_codes=list(code_to_id.keys()))
    if cleaned_df.empty:
        execute_write(
            "UPDATE upload_batches SET processing_status = 'failed' WHERE batch_id = ?",
            (batch_id,),
        )
        return jsonify({"success": False, "error": "No valid records remain after cleaning", "summary": summary}), 400

    # Save cleaned copy to processed folder (preserving raw file unchanged)
    os.makedirs(current_app.config["PROCESSED_FOLDER"], exist_ok=True)
    processed_path = os.path.join(current_app.config["PROCESSED_FOLDER"], f"cleaned_batch_{batch_id}.csv")
    cleaned_df.to_csv(processed_path, index=False)

    insert_rows = []
    for _, row in cleaned_df.iterrows():
        m_id = code_to_id.get(row["meter_id"])
        if m_id:
            insert_rows.append((
                m_id,
                row["timestamp_str"],
                float(row["units_consumed"]),
                None if row["voltage"] != row["voltage"] else float(row["voltage"]),
                None if row["current"] != row["current"] else float(row["current"]),
                None if row["power_factor"] != row["power_factor"] else float(row["power_factor"]),
                row["reading_status"],
                batch_id,
            ))

    backend = current_app.config.get("DB_BACKEND", "sqlite").lower()
    bulk_insert_readings(insert_rows, backend=backend)

    execute_write(
        """
        UPDATE upload_batches
        SET processing_status = 'processed',
            valid_records = ?,
            invalid_records = ?
        WHERE batch_id = ?
        """,
        (summary["cleaned_rows"], summary["dropped_rows"], batch_id),
    )

    log_audit(
        user["user_id"],
        "PROCESS_BATCH",
        "upload_batch",
        batch_id,
        f"Processed {summary['cleaned_rows']} valid records into readings",
    )
    return jsonify({"success": True, "summary": summary, "inserted_count": len(insert_rows)})
