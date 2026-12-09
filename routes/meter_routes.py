from flask import Blueprint, jsonify, render_template, request

from models.consumer import list_consumers
from models.meter import (
    create_meter,
    get_meter,
    list_feeders,
    list_meters,
    update_meter_status,
)
from models.reading import get_meter_readings
from services.audit_service import log_audit
from services.auth_service import get_current_user, roles_required

meter_bp = Blueprint("meters", __name__)


@meter_bp.route("/meters", methods=["GET"])
@roles_required("admin", "officer")
def meters_page():
    status = request.args.get("status", "").strip()
    meters = list_meters(status=status or None)
    consumers = list_consumers()
    feeders = list_feeders()
    return render_template(
        "meters.html",
        meters=meters,
        consumers=consumers,
        feeders=feeders,
        status_filter=status,
    )


@meter_bp.route("/api/v1/meters", methods=["GET", "POST"])
@roles_required("admin", "officer")
def api_meters():
    user = get_current_user()
    if request.method == "GET":
        status = request.args.get("status")
        area_id = request.args.get("area_id")
        return jsonify({
            "success": True,
            "data": list_meters(status=status, area_id=int(area_id) if area_id else None),
        })

    if user["role"] != "admin":
        return jsonify({"success": False, "error": "Only administrators can register meters"}), 403

    data = request.get_json(silent=True) or {}
    required = ("meter_code", "consumer_id", "feeder_id", "installation_date")
    if any(not data.get(k) for k in required):
        return jsonify({"success": False, "error": "meter_code, consumer_id, feeder_id, installation_date are required"}), 400

    try:
        mid = create_meter(
            data["meter_code"],
            int(data["consumer_id"]),
            int(data["feeder_id"]),
            data.get("meter_type", "smart"),
            data.get("meter_status", "active"),
            data["installation_date"],
            data.get("latitude"),
            data.get("longitude"),
        )
        log_audit(user["user_id"], "CREATE_METER", "meter", mid, f"Registered meter {data['meter_code']}")
        return jsonify({"success": True, "meter_id": mid}), 201
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 400


@meter_bp.route("/api/v1/meters/<int:meter_id>", methods=["GET", "PATCH"])
@roles_required("admin", "officer")
def api_meter_detail(meter_id):
    user = get_current_user()
    m = get_meter(meter_id)
    if not m:
        return jsonify({"success": False, "error": "Meter not found"}), 404

    if request.method == "GET":
        return jsonify({"success": True, "data": m})

    if user["role"] != "admin":
        return jsonify({"success": False, "error": "Only administrators can update meter status"}), 403

    data = request.get_json(silent=True) or {}
    new_status = data.get("meter_status")
    if new_status not in ("active", "inactive", "faulty"):
        return jsonify({"success": False, "error": "Invalid meter_status"}), 400
    update_meter_status(meter_id, new_status)
    log_audit(user["user_id"], "UPDATE_METER_STATUS", "meter", meter_id, f"Status set to {new_status}")
    return jsonify({"success": True, "message": "Meter status updated"})


@meter_bp.route("/api/v1/meters/<int:meter_id>/readings", methods=["GET"])
@roles_required("admin", "officer", "inspector")
def api_meter_readings(meter_id):
    user = get_current_user()
    if user["role"] == "inspector":
        from database.db import query_one
        assigned = query_one(
            """
            SELECT 1 FROM inspections i
            JOIN anomalies a ON i.anomaly_id = a.anomaly_id
            WHERE i.inspector_id = ? AND a.meter_id = ?
            LIMIT 1
            """,
            (user["user_id"], int(meter_id)),
        )
        if not assigned:
            return jsonify({"success": False, "error": "Forbidden: meter is not part of your assigned inspections"}), 403
    limit = int(request.args.get("limit", 90))
    readings = get_meter_readings(meter_id, limit=limit)
    return jsonify({"success": True, "data": readings})
