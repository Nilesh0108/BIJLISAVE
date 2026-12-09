from database.db import query_all, query_one


def get_dashboard_summary(start_date=None, end_date=None):
    """Aggregate KPIs for the monitoring dashboard."""
    total_consumers = query_one("SELECT COUNT(*) AS cnt FROM consumers")["cnt"]
    total_meters = query_one("SELECT COUNT(*) AS cnt FROM meters")["cnt"]
    faulty_meters = query_one("SELECT COUNT(*) AS cnt FROM meters WHERE meter_status = 'faulty'")["cnt"]

    reading_where = "WHERE 1=1"
    params = []
    if start_date:
        reading_where += " AND reading_timestamp >= ?"
        params.append(start_date)
    if end_date:
        reading_where += " AND reading_timestamp <= ?"
        params.append(end_date + " 23:59:59")

    total_readings = query_one(
        f"SELECT COUNT(*) AS cnt FROM readings {reading_where}", tuple(params)
    )["cnt"]

    total_units = query_one(
        f"SELECT COALESCE(SUM(units_consumed), 0) AS total_kwh FROM readings {reading_where}",
        tuple(params),
    )["total_kwh"]

    total_anomalies = query_one("SELECT COUNT(*) AS cnt FROM anomalies")["cnt"]
    open_anomalies = query_one(
        "SELECT COUNT(*) AS cnt FROM anomalies WHERE status IN ('open', 'under_review', 'escalated')"
    )["cnt"]
    critical_high = query_one(
        "SELECT COUNT(*) AS cnt FROM anomalies WHERE risk_category IN ('Critical', 'High') AND status != 'closed'"
    )["cnt"]
    pending_inspections = query_one(
        "SELECT COUNT(*) AS cnt FROM inspections WHERE status IN ('pending', 'assigned')"
    )["cnt"]
    completed_inspections = query_one(
        "SELECT COUNT(*) AS cnt FROM inspections WHERE status = 'completed'"
    )["cnt"]

    return {
        "total_consumers": int(total_consumers),
        "total_meters": int(total_meters),
        "faulty_meters": int(faulty_meters),
        "total_readings": int(total_readings),
        "total_units_kwh": round(float(total_units or 0), 2),
        "total_anomalies": int(total_anomalies),
        "open_anomalies": int(open_anomalies),
        "high_risk_anomalies": int(critical_high),
        "pending_inspections": int(pending_inspections),
        "completed_inspections": int(completed_inspections),
    }


def get_consumption_trends(days: int = 30, consumer_type: str | None = None):
    """Return daily and category consumption trends."""
    type_filter = ""
    params = []
    if consumer_type:
        type_filter = " AND c.consumer_type = ?"
        params.append(consumer_type)

    daily = query_all(
        f"""
        SELECT SUBSTR(r.reading_timestamp, 1, 10) AS day,
               ROUND(SUM(r.units_consumed), 2) AS total_kwh,
               ROUND(AVG(r.units_consumed), 2) AS avg_kwh,
               COUNT(*) AS reading_count
        FROM readings r
        JOIN meters m ON r.meter_id = m.meter_id
        JOIN consumers c ON m.consumer_id = c.consumer_id
        WHERE r.reading_status = 'valid' {type_filter}
        GROUP BY SUBSTR(r.reading_timestamp, 1, 10)
        ORDER BY day DESC
        LIMIT ?
        """,
        tuple(params + [int(days)]),
    )
    daily.reverse()

    by_category = query_all(
        """
        SELECT c.consumer_type,
               COUNT(DISTINCT c.consumer_id) AS consumer_count,
               ROUND(SUM(r.units_consumed), 2) AS total_kwh,
               ROUND(AVG(r.units_consumed), 2) AS avg_kwh,
               ROUND(MAX(r.units_consumed), 2) AS max_kwh
        FROM readings r
        JOIN meters m ON r.meter_id = m.meter_id
        JOIN consumers c ON m.consumer_id = c.consumer_id
        GROUP BY c.consumer_type
        ORDER BY total_kwh DESC
        """
    )

    monthly = query_all(
        f"""
        SELECT SUBSTR(r.reading_timestamp, 1, 7) AS month,
               ROUND(SUM(r.units_consumed), 2) AS total_kwh,
               ROUND(AVG(r.units_consumed), 2) AS avg_kwh
        FROM readings r
        JOIN meters m ON r.meter_id = m.meter_id
        JOIN consumers c ON m.consumer_id = c.consumer_id
        WHERE r.reading_status = 'valid' {type_filter}
        GROUP BY SUBSTR(r.reading_timestamp, 1, 7)
        ORDER BY month ASC
        """,
        tuple(params),
    )

    return {"daily": daily, "monthly": monthly, "by_category": by_category}


def get_area_analytics(consumer_type: str | None = None):
    """Return area-wise consumption, anomaly counts, and mapped meter locations."""
    type_clause = "WHERE c.consumer_type = ?" if consumer_type else ""
    params = (consumer_type,) if consumer_type else ()

    areas = query_all(
        f"""
        SELECT a.area_id, a.area_name, a.district, a.latitude, a.longitude,
               COUNT(DISTINCT m.meter_id) AS meter_count,
               COUNT(DISTINCT an.anomaly_id) AS anomaly_count,
               ROUND(COALESCE(AVG(an.risk_score), 0), 2) AS avg_risk_score,
               ROUND(COALESCE(SUM(r_sum.total_kwh), 0), 2) AS total_kwh
        FROM areas a
        LEFT JOIN consumers c ON c.area_id = a.area_id
        LEFT JOIN meters m ON m.consumer_id = c.consumer_id
        LEFT JOIN anomalies an ON an.meter_id = m.meter_id
        LEFT JOIN (
            SELECT meter_id, SUM(units_consumed) AS total_kwh
            FROM readings
            GROUP BY meter_id
        ) r_sum ON r_sum.meter_id = m.meter_id
        {type_clause}
        GROUP BY a.area_id, a.area_name, a.district, a.latitude, a.longitude
        ORDER BY anomaly_count DESC, avg_risk_score DESC
        """,
        params,
    )

    hotspots = query_all(
        f"""
        SELECT m.meter_id, m.meter_code, m.latitude, m.longitude, m.meter_status,
               c.name AS consumer_name, c.consumer_type,
               a.area_name, f.feeder_code,
               COUNT(an.anomaly_id) AS anomaly_count,
               ROUND(COALESCE(MAX(an.risk_score), 0), 2) AS max_risk_score,
               COALESCE(MAX(an.risk_category), 'Low') AS risk_category
        FROM meters m
        JOIN consumers c ON m.consumer_id = c.consumer_id
        JOIN areas a ON c.area_id = a.area_id
        JOIN feeders f ON m.feeder_id = f.feeder_id
        LEFT JOIN anomalies an ON an.meter_id = m.meter_id
        {type_clause}
        GROUP BY m.meter_id, m.meter_code, m.latitude, m.longitude, m.meter_status,
                 c.name, c.consumer_type, a.area_name, f.feeder_code
        ORDER BY max_risk_score DESC
        """,
        params,
    )

    feeders = query_all(
        """
        SELECT f.feeder_id, f.feeder_code, a.area_name, f.feeder_capacity,
               COUNT(DISTINCT m.meter_id) AS meter_count,
               COUNT(DISTINCT an.anomaly_id) AS anomaly_count
        FROM feeders f
        JOIN areas a ON f.area_id = a.area_id
        LEFT JOIN meters m ON m.feeder_id = f.feeder_id
        LEFT JOIN anomalies an ON an.meter_id = m.meter_id
        GROUP BY f.feeder_id, f.feeder_code, a.area_name, f.feeder_capacity
        ORDER BY anomaly_count DESC
        """
    )

    return {"areas": areas, "hotspots": hotspots, "feeders": feeders}


def get_anomaly_breakdown():
    """Return anomaly counts grouped by risk_category, status, and anomaly_type."""
    by_risk = query_all(
        "SELECT risk_category, COUNT(*) AS count FROM anomalies GROUP BY risk_category"
    )
    by_type = query_all(
        "SELECT anomaly_type, COUNT(*) AS count FROM anomalies GROUP BY anomaly_type ORDER BY count DESC"
    )
    by_status = query_all(
        "SELECT status, COUNT(*) AS count FROM anomalies GROUP BY status"
    )
    return {"by_risk": by_risk, "by_type": by_type, "by_status": by_status}
