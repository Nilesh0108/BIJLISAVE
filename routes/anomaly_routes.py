import json
import pandas as pd
from flask import Blueprint, current_app, jsonify, render_template, request

from database.db import execute_write, query_all, query_one
from ml.evaluate import build_labelled_validation_dataset, evaluate_detector
from ml.predict import load_model_artifact, run_prediction
from ml.train_model import train_and_save_model
from models.anomaly import (
    get_anomaly,
    list_anomalies,
    save_detected_anomalies,
    update_anomaly_status,
)
from models.reading import get_all_readings_for_ml
from models.user import list_users
from services.audit_service import log_audit
from services.auth_service import get_current_user, roles_required

anomaly_bp = Blueprint("anomalies", __name__)


@anomaly_bp.route("/anomalies", methods=["GET"])
@roles_required("admin", "officer")
def anomalies_page():
    risk_category = request.args.get("risk_category", "").strip()
    status = request.args.get("status", "").strip()
    anomalies = list_anomalies(
        risk_category=risk_category or None,
        status=status or None,
        limit=250,
    )
    inspectors = list_users(role="inspector")
    return render_template(
        "anomalies.html",
        anomalies=anomalies,
        inspectors=inspectors,
        filters={"risk_category": risk_category, "status": status},
    )


@anomaly_bp.route("/ml-monitoring", methods=["GET"])
@roles_required("admin", "officer")
def ml_monitoring_page():
    model_runs = query_all("SELECT * FROM model_runs ORDER BY model_run_id DESC")
    active_model = next((m for m in model_runs if m["is_active"]), model_runs[0] if model_runs else None)
    eval_data = {}
    if active_model and active_model.get("evaluation_metrics"):
        try:
            eval_data = json.loads(active_model["evaluation_metrics"])
        except Exception:
            eval_data = {}
    return render_template(
        "ml_monitoring.html",
        model_runs=model_runs,
        active_model=active_model,
        eval_data=eval_data,
    )


# --- Anomaly REST APIs ---

@anomaly_bp.route("/api/v1/anomalies", methods=["GET"])
@roles_required("admin", "officer")
def api_anomalies():
    risk_category = request.args.get("risk_category")
    status = request.args.get("status")
    limit = int(request.args.get("limit", 200))
    return jsonify({
        "success": True,
        "data": list_anomalies(risk_category=risk_category, status=status, limit=limit),
    })


@anomaly_bp.route("/api/v1/anomalies/high-risk", methods=["GET"])
@roles_required("admin", "officer")
def api_high_risk_anomalies():
    rows = query_all(
        """
        SELECT a.*, m.meter_code, c.name AS consumer_name, c.consumer_type, ar.area_name
        FROM anomalies a
        JOIN meters m ON a.meter_id = m.meter_id
        JOIN consumers c ON m.consumer_id = c.consumer_id
        JOIN areas ar ON c.area_id = ar.area_id
        WHERE a.risk_category IN ('High', 'Critical')
        ORDER BY a.risk_score DESC
        LIMIT 100
        """
    )
    return jsonify({"success": True, "data": rows})


@anomaly_bp.route("/api/v1/anomalies/<int:anomaly_id>", methods=["GET", "PATCH"])
@roles_required("admin", "officer")
def api_anomaly_detail(anomaly_id):
    user = get_current_user()
    a = get_anomaly(anomaly_id)
    if not a:
        return jsonify({"success": False, "error": "Anomaly not found"}), 404

    if request.method == "GET":
        return jsonify({"success": True, "data": a})

    data = request.get_json(silent=True) or {}
    new_status = data.get("status")
    if new_status not in ("open", "under_review", "closed", "escalated"):
        return jsonify({"success": False, "error": "Invalid anomaly status"}), 400
    update_anomaly_status(anomaly_id, new_status)
    log_audit(user["user_id"], "UPDATE_ANOMALY_STATUS", "anomaly", anomaly_id, f"Status changed to {new_status}")
    return jsonify({"success": True, "message": "Anomaly status updated"})


# --- ML REST APIs ---

@anomaly_bp.route("/api/v1/ml/train", methods=["POST"])
@roles_required("admin")
def api_ml_train():
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    contamination = float(data.get("contamination", current_app.config["DEFAULT_CONTAMINATION"]))
    z_threshold = float(data.get("z_threshold", current_app.config["DEFAULT_ZSCORE_THRESHOLD"]))

    rows = get_all_readings_for_ml()
    if not rows:
        return jsonify({"success": False, "error": "No valid readings in database to train model"}), 400

    df = pd.DataFrame(rows)
    result = train_and_save_model(
        df,
        model_dir=current_app.config["MODEL_FOLDER"],
        contamination=contamination,
        z_threshold=z_threshold,
    )

    execute_write("UPDATE model_runs SET is_active = 0")
    execute_write(
        """
        INSERT INTO model_runs
        (model_version, algorithm, parameters, evaluation_metrics, model_location, is_active)
        VALUES (?, ?, ?, ?, ?, 1)
        """,
        (
            result["model_version"],
            result["algorithm"],
            json.dumps(result["parameters"]),
            json.dumps(result["evaluation_metrics"]),
            result["model_location"],
        ),
    )

    log_audit(
        user["user_id"],
        "TRAIN_ML_MODEL",
        "model_run",
        result["model_version"],
        f"Trained Isolation Forest on {result['training_rows']} rows",
    )
    return jsonify({"success": True, "data": result})


@anomaly_bp.route("/api/v1/ml/detect", methods=["POST"])
@roles_required("admin", "officer")
def api_ml_detect():
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    z_threshold = data.get("z_threshold")
    clear_existing = bool(data.get("replace_open", False))

    active = query_one("SELECT * FROM model_runs WHERE is_active = 1 ORDER BY model_run_id DESC LIMIT 1")
    rows = get_all_readings_for_ml()
    if not rows:
        return jsonify({"success": False, "error": "No valid readings available for detection"}), 400

    df = pd.DataFrame(rows)

    # Auto-train initial model if none exists yet
    if not active:
        train_res = train_and_save_model(
            df,
            model_dir=current_app.config["MODEL_FOLDER"],
            contamination=current_app.config["DEFAULT_CONTAMINATION"],
            z_threshold=current_app.config["DEFAULT_ZSCORE_THRESHOLD"],
        )
        execute_write(
            """
            INSERT INTO model_runs
            (model_version, algorithm, parameters, evaluation_metrics, model_location, is_active)
            VALUES (?, ?, ?, ?, ?, 1)
            """,
            (
                train_res["model_version"],
                train_res["algorithm"],
                json.dumps(train_res["parameters"]),
                json.dumps(train_res["evaluation_metrics"]),
                train_res["model_location"],
            ),
        )
        model_path = train_res["model_location"]
    else:
        model_path = active["model_location"]

    results_df, model_version = run_prediction(
        df,
        model_path=model_path,
        z_threshold=float(z_threshold) if z_threshold is not None else None,
    )

    flagged = results_df[results_df["is_anomaly"]].copy()
    if clear_existing:
        execute_write("DELETE FROM anomalies WHERE status = 'open'")

    # Keep highest-risk alert per (meter_id, anomaly_type) so every suspicious meter is surfaced cleanly
    flagged = (
        flagged.sort_values("risk_score", ascending=False)
        .drop_duplicates(subset=["db_meter_id", "anomaly_type"], keep="first")
        .head(300)
    )
    records = [
        (
            int(row.db_meter_id),
            pd.Timestamp(row.timestamp).strftime("%Y-%m-%d %H:%M:%S"),
            str(row.anomaly_type),
            float(row.anomaly_score),
            float(row.z_score),
            float(row.risk_score),
            str(row.risk_category),
            str(row.explanation),
            model_version,
        )
        for row in flagged.itertuples(index=False)
    ]

    if records:
        save_detected_anomalies(records)

    log_audit(
        user["user_id"],
        "RUN_ANOMALY_DETECTION",
        "model_run",
        model_version,
        f"Flagged {len(records)} anomaly records across {len(df)} readings",
    )

    return jsonify({
        "success": True,
        "model_version": model_version,
        "total_readings_analyzed": len(df),
        "anomalies_detected": len(records),
    })


@anomaly_bp.route("/api/v1/ml/model-info", methods=["GET"])
@roles_required("admin", "officer")
def api_ml_model_info():
    runs = query_all("SELECT * FROM model_runs ORDER BY model_run_id DESC")
    active = next((r for r in runs if r["is_active"]), None)
    return jsonify({"success": True, "active_model": active, "history": runs})


@anomaly_bp.route("/api/v1/ml/evaluation", methods=["GET"])
@roles_required("admin", "officer")
def api_ml_evaluation():
    active = query_one("SELECT * FROM model_runs WHERE is_active = 1 ORDER BY model_run_id DESC LIMIT 1")
    if not active:
        return jsonify({"success": False, "error": "No trained model found"}), 404

    artifact = load_model_artifact(active["model_location"])
    eval_metrics = evaluate_detector(artifact["detector"], build_labelled_validation_dataset())
    return jsonify({"success": True, "model_version": active["model_version"], "evaluation": eval_metrics})
