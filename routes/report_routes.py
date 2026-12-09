from flask import Blueprint, Response, jsonify, render_template, request

from models.anomaly import list_anomalies
from models.inspection import list_inspections
from services.analytics import get_area_analytics, get_consumption_trends
from services.audit_service import log_audit
from services.auth_service import get_current_user, roles_required
from services.report_generator import generate_excel_report, generate_pdf_report

report_bp = Blueprint("reports", __name__)


@report_bp.route("/reports", methods=["GET"])
@roles_required("admin", "officer")
def reports_page():
    return render_template("reports.html")


@report_bp.route("/api/v1/reports/consumption", methods=["GET"])
@roles_required("admin", "officer")
def api_report_consumption():
    days = int(request.args.get("days", 30))
    return jsonify({"success": True, "data": get_consumption_trends(days=days)})


@report_bp.route("/api/v1/reports/anomalies", methods=["GET"])
@roles_required("admin", "officer")
def api_report_anomalies():
    risk = request.args.get("risk_category")
    return jsonify({"success": True, "data": list_anomalies(risk_category=risk, limit=500)})


@report_bp.route("/api/v1/reports/inspections", methods=["GET"])
@roles_required("admin", "officer")
def api_report_inspections():
    status = request.args.get("status")
    return jsonify({"success": True, "data": list_inspections(status=status)})


@report_bp.route("/api/v1/reports/export/excel", methods=["GET"])
@roles_required("admin", "officer")
def api_export_excel():
    user = get_current_user()
    report_type = request.args.get("type", "all")

    trends = get_consumption_trends(days=60)
    anomalies = list_anomalies(limit=300)
    inspections = list_inspections()
    areas = get_area_analytics()["areas"]

    sheets = {}
    if report_type in ("all", "consumption"):
        sheets["Consumption_Monthly"] = (
            ["Month", "Total kWh", "Avg kWh"],
            [[m["month"], m["total_kwh"], m["avg_kwh"]] for m in trends["monthly"]],
        )
    if report_type in ("all", "anomalies"):
        sheets["Anomalies"] = (
            ["ID", "Meter", "Consumer", "Area", "Type", "Risk Score", "Category", "Status"],
            [
                [
                    a["anomaly_id"],
                    a["meter_code"],
                    a["consumer_name"],
                    a["area_name"],
                    a["anomaly_type"],
                    a["risk_score"],
                    a["risk_category"],
                    a["status"],
                ]
                for a in anomalies
            ],
        )
    if report_type in ("all", "inspections"):
        sheets["Inspections"] = (
            ["ID", "Meter", "Inspector", "Date", "Status", "Confirmed Theft", "Findings"],
            [
                [
                    i["inspection_id"],
                    i["meter_code"],
                    i["inspector_name"],
                    i["inspection_date"] or "",
                    i["status"],
                    "Yes" if i["confirmed_theft"] == 1 else ("No" if i["confirmed_theft"] == 0 else "Pending"),
                    i["findings"] or "",
                ]
                for i in inspections
            ],
        )
    if report_type in ("all", "areas"):
        sheets["Area_Analytics"] = (
            ["Area", "District", "Meters", "Anomalies", "Avg Risk", "Total kWh"],
            [
                [ar["area_name"], ar["district"], ar["meter_count"], ar["anomaly_count"], ar["avg_risk_score"], ar["total_kwh"]]
                for ar in areas
            ],
        )

    xlsx_bytes = generate_excel_report("BijliSave Monitoring Report", sheets)
    log_audit(user["user_id"], "EXPORT_EXCEL_REPORT", "report", report_type, "Exported Excel report")
    return Response(
        xlsx_bytes,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=bijlisave_{report_type}_report.xlsx"},
    )


@report_bp.route("/api/v1/reports/export/pdf", methods=["GET"])
@roles_required("admin", "officer")
def api_export_pdf():
    user = get_current_user()
    report_type = request.args.get("type", "all")
    anomalies = list_anomalies(limit=40)
    inspections = list_inspections()
    areas = get_area_analytics()["areas"]

    sections = []
    if report_type in ("all", "anomalies"):
        sections.append((
            "Top Risk Anomalies",
            ["ID", "Meter", "Area", "Type", "Risk", "Category", "Status"],
            [
                [a["anomaly_id"], a["meter_code"], a["area_name"], a["anomaly_type"], a["risk_score"], a["risk_category"], a["status"]]
                for a in anomalies
            ],
        ))
    if report_type in ("all", "inspections"):
        sections.append((
            "Field Inspections",
            ["ID", "Meter", "Inspector", "Status", "Date"],
            [
                [i["inspection_id"], i["meter_code"], i["inspector_name"], i["status"], i["inspection_date"] or "-"]
                for i in inspections[:30]
            ],
        ))
    if report_type in ("all", "areas"):
        sections.append((
            "Area-Wise Summary",
            ["Area", "Meters", "Anomalies", "Avg Risk", "Total kWh"],
            [[ar["area_name"], ar["meter_count"], ar["anomaly_count"], ar["avg_risk_score"], ar["total_kwh"]] for ar in areas],
        ))

    pdf_bytes = generate_pdf_report(
        "BijliSave - Electricity Monitoring & Anomaly Report",
        f"Report Scope: {report_type.upper()} | Decision-Support Output (Requires Physical Verification)",
        sections,
    )
    log_audit(user["user_id"], "EXPORT_PDF_REPORT", "report", report_type, "Exported PDF report")
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=bijlisave_{report_type}_report.pdf"},
    )
