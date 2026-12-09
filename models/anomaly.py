from database.db import execute_many, execute_write, query_all, query_one


def list_anomalies(risk_category: str | None = None, status: str | None = None, limit: int = 200):
    sql = """
        SELECT a.anomaly_id, a.meter_id, m.meter_code, c.consumer_code, c.name AS consumer_name,
               c.consumer_type, ar.area_name, f.feeder_code,
               a.reading_timestamp, a.anomaly_type, a.anomaly_score, a.z_score,
               a.risk_score, a.risk_category, a.explanation, a.model_version,
               a.status, a.detected_at
        FROM anomalies a
        JOIN meters m ON a.meter_id = m.meter_id
        JOIN consumers c ON m.consumer_id = c.consumer_id
        JOIN areas ar ON c.area_id = ar.area_id
        JOIN feeders f ON m.feeder_id = f.feeder_id
        WHERE 1=1
    """
    params = []
    if risk_category:
        sql += " AND a.risk_category = ?"
        params.append(risk_category)
    if status:
        sql += " AND a.status = ?"
        params.append(status)
    sql += " ORDER BY a.risk_score DESC, a.detected_at DESC LIMIT ?"
    params.append(int(limit))
    return query_all(sql, tuple(params))


def get_anomaly(anomaly_id: int):
    return query_one(
        """
        SELECT a.*, m.meter_code, c.consumer_code, c.name AS consumer_name,
               c.consumer_type, ar.area_name
        FROM anomalies a
        JOIN meters m ON a.meter_id = m.meter_id
        JOIN consumers c ON m.consumer_id = c.consumer_id
        JOIN areas ar ON c.area_id = ar.area_id
        WHERE a.anomaly_id = ?
        """,
        (int(anomaly_id),),
    )


def update_anomaly_status(anomaly_id: int, status: str):
    execute_write(
        "UPDATE anomalies SET status = ? WHERE anomaly_id = ?",
        (status, int(anomaly_id)),
    )


def save_detected_anomalies(records: list[tuple]):
    """Batch insert detected anomaly records."""
    sql = """
        INSERT INTO anomalies
        (meter_id, reading_timestamp, anomaly_type, anomaly_score, z_score,
         risk_score, risk_category, explanation, model_version, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'open')
    """
    execute_many(sql, records)
