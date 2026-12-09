from flask import Blueprint, jsonify, render_template, request

from models.anomaly import update_anomaly_status
from models.inspection import (
    create_inspection,
    get_inspection,
    list_inspections,
    update_inspection,
)
from models.user import list_users
from services.audit_service import log_audit
from services.auth_service import get_current_user, login_required, roles_required

inspection_bp = Blueprint("inspections", __name__)


@inspection_bp.route("/inspections", methods=["GET"])
@login_required
def inspections_page():
    user = get_current_user()
    status = request.args.get("status", "").strip()
    inspector_filter = user["user_id"] if user["role"] == "inspector" else None
    inspections = list_inspections(inspector_id=inspector_filter, status=status or None)
    inspectors = list_users(role="inspector")
    return render_template(
        "inspections.html",
        inspections=inspections,
        inspectors=inspectors,
        status_filter=status,
    )


@inspection_bp.route("/api/v1/inspections", methods=["GET", "POST"])
@login_required
def api_inspections():
    user = get_current_user()
    if request.method == "GET":
        status = request.args.get("status")
        inspector_id = user["user_id"] if user["role"] == "inspector" else None
        return jsonify({"success": True, "data": list_inspections(inspector_id=inspector_id, status=status)})

    if user["role"] not in ("admin", "officer"):
        return jsonify({"success": False, "error": "Only officers or administrators can assign inspections"}), 403

    data = request.get_json(silent=True) or {}
    anomaly_id = data.get("anomaly_id")
    inspector_id = data.get("inspector_id")
    inspection_date = data.get("inspection_date")
    if not anomaly_id or not inspector_id:
        return jsonify({"success": False, "error": "anomaly_id and inspector_id are required"}), 400

    iid = create_inspection(int(anomaly_id), int(inspector_id), inspection_date)
    update_anomaly_status(int(anomaly_id), "under_review")
    log_audit(
        user["user_id"],
        "ASSIGN_INSPECTION",
        "inspection",
        iid,
        f"Assigned anomaly {anomaly_id} to inspector {inspector_id}",
    )
    return jsonify({"success": True, "inspection_id": iid}), 201


@inspection_bp.route("/api/v1/inspections/assigned", methods=["GET"])
@roles_required("inspector", "officer", "admin")
def api_assigned_inspections():
    user = get_current_user()
    if user["role"] == "inspector":
        rows = list_inspections(inspector_id=user["user_id"])
    else:
        rows = list_inspections(status="assigned")
    return jsonify({"success": True, "data": rows})


@inspection_bp.route("/api/v1/inspections/<int:inspection_id>", methods=["GET", "PATCH"])
@login_required
def api_inspection_detail(inspection_id):
    user = get_current_user()
    insp = get_inspection(inspection_id)
    if not insp:
        return jsonify({"success": False, "error": "Inspection not found"}), 404

    if user["role"] == "inspector" and insp["inspector_id"] != user["user_id"]:
        return jsonify({"success": False, "error": "Forbidden: not assigned to this case"}), 403

    if request.method == "GET":
        return jsonify({"success": True, "data": insp})

    data = request.get_json(silent=True) or {}
    new_status = data.get("status", insp["status"])
    if new_status not in ("pending", "assigned", "completed", "inconclusive"):
        return jsonify({"success": False, "error": "Invalid inspection status"}), 400

    findings = data.get("findings")
    confirmed_theft = data.get("confirmed_theft")
    inspection_date = data.get("inspection_date")

    update_inspection(
        inspection_id,
        status=new_status,
        findings=findings,
        confirmed_theft=confirmed_theft,
        inspection_date=inspection_date,
    )

    if new_status == "completed":
        update_anomaly_status(insp["anomaly_id"], "closed")
    elif new_status == "inconclusive":
        update_anomaly_status(insp["anomaly_id"], "escalated")

    log_audit(
        user["user_id"],
        "UPDATE_INSPECTION",
        "inspection",
        inspection_id,
        f"Updated status={new_status}, confirmed_theft={confirmed_theft}",
    )
    return jsonify({"success": True, "message": "Inspection updated"})
