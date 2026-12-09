from database.db import execute_write, query_all, query_one


def list_meters(status: str | None = None, area_id: int | None = None):
    sql = """
        SELECT m.meter_id, m.meter_code, m.consumer_id, c.consumer_code, c.name AS consumer_name,
               c.consumer_type, m.feeder_id, f.feeder_code, a.area_id, a.area_name,
               m.meter_type, m.meter_status, m.installation_date, m.latitude, m.longitude
        FROM meters m
        JOIN consumers c ON m.consumer_id = c.consumer_id
        JOIN feeders f ON m.feeder_id = f.feeder_id
        JOIN areas a ON c.area_id = a.area_id
        WHERE 1=1
    """
    params = []
    if status:
        sql += " AND m.meter_status = ?"
        params.append(status)
    if area_id:
        sql += " AND a.area_id = ?"
        params.append(int(area_id))
    sql += " ORDER BY m.meter_id"
    return query_all(sql, tuple(params))


def get_meter(meter_id: int):
    return query_one(
        """
        SELECT m.*, c.consumer_code, c.name AS consumer_name, c.consumer_type,
               f.feeder_code, a.area_name
        FROM meters m
        JOIN consumers c ON m.consumer_id = c.consumer_id
        JOIN feeders f ON m.feeder_id = f.feeder_id
        JOIN areas a ON c.area_id = a.area_id
        WHERE m.meter_id = ?
        """,
        (int(meter_id),),
    )


def get_meter_by_code(meter_code: str):
    return query_one("SELECT * FROM meters WHERE meter_code = ?", (meter_code.strip(),))


def create_meter(
    meter_code: str,
    consumer_id: int,
    feeder_id: int,
    meter_type: str,
    meter_status: str,
    installation_date: str,
    latitude=None,
    longitude=None,
) -> int:
    return execute_write(
        """
        INSERT INTO meters (meter_code, consumer_id, feeder_id, meter_type, meter_status, installation_date, latitude, longitude)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            meter_code.strip(),
            int(consumer_id),
            int(feeder_id),
            meter_type,
            meter_status,
            installation_date,
            latitude,
            longitude,
        ),
    )


def update_meter_status(meter_id: int, meter_status: str):
    execute_write(
        "UPDATE meters SET meter_status = ? WHERE meter_id = ?",
        (meter_status, int(meter_id)),
    )


def list_feeders():
    return query_all(
        """
        SELECT f.*, a.area_name
        FROM feeders f
        JOIN areas a ON f.area_id = a.area_id
        ORDER BY f.feeder_code
        """
    )
