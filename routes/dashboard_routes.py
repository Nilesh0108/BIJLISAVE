from flask import Blueprint, jsonify, redirect, render_template, request, url_for

from models.anomaly import list_anomalies
from services.analytics import (
    get_anomaly_breakdown,
    get_area_analytics,
    get_consumption_trends,
    get_dashboard_summary,
)
from services.auth_service import get_current_user, login_required, roles_required

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/", methods=["GET"])
@dashboard_bp.route("/dashboard", methods=["GET"])
@login_required
def dashboard_page():
    user = get_current_user()
    if user["role"] == "inspector":
        return redirect(url_for("inspections.inspections_page"))
    summary = get_dashboard_summary()
    recent_anomalies = list_anomalies(limit=8)
    return render_template("dashboard.html", summary=summary, recent_anomalies=recent_anomalies)


@dashboard_bp.route("/analytics", methods=["GET"])
@roles_required("admin", "officer")
def analytics_page():
    return render_template("analytics.html")


@dashboard_bp.route("/map", methods=["GET"])
@roles_required("admin", "officer")
def map_page():
    return render_template("map.html")


# --- REST APIs ---

@dashboard_bp.route("/api/v1/dashboard/summary", methods=["GET"])
@roles_required("admin", "officer")
def api_summary():
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    return jsonify({"success": True, "data": get_dashboard_summary(start_date, end_date)})


@dashboard_bp.route("/api/v1/dashboard/consumption", methods=["GET"])
@roles_required("admin", "officer")
def api_consumption():
    days = int(request.args.get("days", 30))
    consumer_type = request.args.get("consumer_type") or None
    return jsonify({"success": True, "data": get_consumption_trends(days=days, consumer_type=consumer_type)})


@dashboard_bp.route("/api/v1/dashboard/anomalies", methods=["GET"])
@roles_required("admin", "officer")
def api_anomalies_breakdown():
    return jsonify({"success": True, "data": get_anomaly_breakdown()})


@dashboard_bp.route("/api/v1/dashboard/areas", methods=["GET"])
@roles_required("admin", "officer")
def api_areas():
    consumer_type = request.args.get("consumer_type") or None
    return jsonify({"success": True, "data": get_area_analytics(consumer_type=consumer_type)})


@dashboard_bp.route("/api/v1/dashboard/losses", methods=["GET"])
@roles_required("admin", "officer")
def api_losses():
    """Summarize feeder-level meter capacity vs recorded consumption & anomaly concentration."""
    area_data = get_area_analytics()
    return jsonify({"success": True, "data": area_data["feeders"]})
