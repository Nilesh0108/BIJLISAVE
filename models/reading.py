from database.db import execute_many, query_all


def get_meter_readings(meter_id: int, limit: int = 120):
    return query_all(
        """
        SELECT reading_id, meter_id, reading_timestamp, units_consumed,
               voltage, current, power_factor, reading_status
        FROM readings
        WHERE meter_id = ?
        ORDER BY reading_timestamp DESC
        LIMIT ?
        """,
        (int(meter_id), int(limit)),
    )


def get_all_readings_for_ml():
    """Fetch all valid readings joined with meter_code and consumer_type for ML training/inference."""
    return query_all(
        """
        SELECT r.meter_id AS db_meter_id, m.meter_code AS meter_id,
               r.reading_timestamp AS timestamp, r.units_consumed,
               c.consumer_type
        FROM readings r
        JOIN meters m ON r.meter_id = m.meter_id
        JOIN consumers c ON m.consumer_id = c.consumer_id
        WHERE r.reading_status = 'valid'
        ORDER BY r.meter_id, r.reading_timestamp
        """
    )


def bulk_insert_readings(rows: list[tuple], backend: str = "sqlite"):
    ignore_kw = "INSERT IGNORE" if backend == "mysql" else "INSERT OR IGNORE"
    sql = f"""
        {ignore_kw} INTO readings
        (meter_id, reading_timestamp, units_consumed, voltage, current, power_factor, reading_status, batch_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    execute_many(sql, rows)
