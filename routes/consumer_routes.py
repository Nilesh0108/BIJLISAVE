from flask import Blueprint, jsonify, render_template, request

from models.consumer import (
    create_consumer,
    delete_consumer,
    get_consumer,
    list_areas,
    list_consumers,
    update_consumer,
)
from services.audit_service import log_audit
from services.auth_service import get_current_user, roles_required

consumer_bp = Blueprint("consumers", __name__)


@consumer_bp.route("/consumers", methods=["GET"])
@roles_required("admin", "officer")
def consumers_page():
    search = request.args.get("search", "").strip()
    consumer_type = request.args.get("consumer_type", "").strip()
    area_id = request.args.get("area_id", "").strip()
    consumers = list_consumers(
        search=search or None,
        consumer_type=consumer_type or None,
        area_id=int(area_id) if area_id else None,
    )
    areas = list_areas()
    return render_template(
        "consumers.html",
        consumers=consumers,
        areas=areas,
        filters={"search": search, "consumer_type": consumer_type, "area_id": area_id},
    )


@consumer_bp.route("/api/v1/consumers", methods=["GET", "POST"])
@roles_required("admin", "officer")
def api_consumers():
    user = get_current_user()
    if request.method == "GET":
        search = request.args.get("search")
        consumer_type = request.args.get("consumer_type")
        area_id = request.args.get("area_id")
        data = list_consumers(
            search=search,
            consumer_type=consumer_type,
            area_id=int(area_id) if area_id else None,
        )
        return jsonify({"success": True, "data": data})

    if user["role"] != "admin":
        return jsonify({"success": False, "error": "Only administrators can register consumers"}), 403

    data = request.get_json(silent=True) or {}
    required = ("consumer_code", "name", "consumer_type", "area_id")
    if any(not data.get(k) for k in required):
        return jsonify({"success": False, "error": "consumer_code, name, consumer_type, area_id are required"}), 400
    try:
        cid = create_consumer(
            data["consumer_code"],
            data["name"],
            data["consumer_type"],
            int(data["area_id"]),
            float(data.get("sanctioned_load_kw", 2.0)),
        )
        log_audit(user["user_id"], "CREATE_CONSUMER", "consumer", cid, f"Created {data['consumer_code']}")
        return jsonify({"success": True, "consumer_id": cid}), 201
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 400


@consumer_bp.route("/api/v1/consumers/<int:consumer_id>", methods=["GET", "PUT", "DELETE"])
@roles_required("admin", "officer")
def api_consumer_detail(consumer_id):
    user = get_current_user()
    if request.method == "GET":
        c = get_consumer(consumer_id)
        if not c:
            return jsonify({"success": False, "error": "Consumer not found"}), 404
        return jsonify({"success": True, "data": c})

    if request.method == "PUT":
        if user["role"] != "admin":
            return jsonify({"success": False, "error": "Only administrators can modify consumers"}), 403
        data = request.get_json(silent=True) or {}
        if not get_consumer(consumer_id):
            return jsonify({"success": False, "error": "Consumer not found"}), 404
        update_consumer(
            consumer_id,
            data.get("name", ""),
            data.get("consumer_type", "residential"),
            int(data.get("area_id", 1)),
            float(data.get("sanctioned_load_kw", 2.0)),
        )
        log_audit(user["user_id"], "UPDATE_CONSUMER", "consumer", consumer_id, "Updated consumer details")
        return jsonify({"success": True, "message": "Consumer updated"})

    if user["role"] != "admin":
        return jsonify({"success": False, "error": "Only administrators can delete consumers"}), 403
    delete_consumer(consumer_id)
    log_audit(user["user_id"], "DELETE_CONSUMER", "consumer", consumer_id, "Deleted consumer")
    return jsonify({"success": True, "message": "Consumer deleted"})
