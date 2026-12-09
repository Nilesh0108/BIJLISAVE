from database.db import execute_write, query_all, query_one


def list_inspections(inspector_id: int | None = None, status: str | None = None):
    sql = """
        SELECT i.inspection_id, i.anomaly_id, i.inspector_id, u.name AS inspector_name,
               i.inspection_date, i.findings, i.confirmed_theft, i.status,
               i.created_at, i.updated_at,
               a.anomaly_type, a.risk_score, a.risk_category, a.explanation,
               m.meter_code, c.consumer_code, c.name AS consumer_name, ar.area_name
        FROM inspections i
        JOIN users u ON i.inspector_id = u.user_id
        JOIN anomalies a ON i.anomaly_id = a.anomaly_id
        JOIN meters m ON a.meter_id = m.meter_id
        JOIN consumers c ON m.consumer_id = c.consumer_id
        JOIN areas ar ON c.area_id = ar.area_id
        WHERE 1=1
    """
    params = []
    if inspector_id is not None:
        sql += " AND i.inspector_id = ?"
        params.append(int(inspector_id))
    if status:
        sql += " AND i.status = ?"
        params.append(status)
    sql += " ORDER BY i.inspection_id DESC"
    return query_all(sql, tuple(params))


def get_inspection(inspection_id: int):
    return query_one(
        """
        SELECT i.*, u.name AS inspector_name, a.anomaly_type, a.risk_score, a.risk_category,
               m.meter_code, c.name AS consumer_name
        FROM inspections i
        JOIN users u ON i.inspector_id = u.user_id
        JOIN anomalies a ON i.anomaly_id = a.anomaly_id
        JOIN meters m ON a.meter_id = m.meter_id
        JOIN consumers c ON m.consumer_id = c.consumer_id
        WHERE i.inspection_id = ?
        """,
        (int(inspection_id),),
    )


def create_inspection(anomaly_id: int, inspector_id: int, inspection_date: str | None = None) -> int:
    return execute_write(
        """
        INSERT INTO inspections (anomaly_id, inspector_id, inspection_date, status)
        VALUES (?, ?, ?, 'assigned')
        """,
        (int(anomaly_id), int(inspector_id), inspection_date),
    )


def update_inspection(
    inspection_id: int,
    status: str,
    findings: str | None = None,
    confirmed_theft=None,
    inspection_date: str | None = None,
):
    theft_val = None if confirmed_theft is None else (1 if confirmed_theft else 0)
    execute_write(
        """
        UPDATE inspections
        SET status = ?,
            findings = COALESCE(?, findings),
            confirmed_theft = ?,
            inspection_date = COALESCE(?, inspection_date),
            updated_at = CURRENT_TIMESTAMP
        WHERE inspection_id = ?
        """,
        (status, findings, theft_val, inspection_date, int(inspection_id)),
    )
