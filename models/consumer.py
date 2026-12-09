from database.db import execute_write, query_all, query_one


def list_consumers(search: str | None = None, consumer_type: str | None = None, area_id: int | None = None):
    sql = """
        SELECT c.consumer_id, c.consumer_code, c.name, c.consumer_type,
               c.area_id, a.area_name, a.district, c.sanctioned_load_kw,
               COUNT(m.meter_id) AS meter_count
        FROM consumers c
        JOIN areas a ON c.area_id = a.area_id
        LEFT JOIN meters m ON m.consumer_id = c.consumer_id
        WHERE 1=1
    """
    params = []
    if search:
        sql += " AND (LOWER(c.consumer_code) LIKE LOWER(?) OR LOWER(c.name) LIKE LOWER(?))"
        like = f"%{search.strip()}%"
        params.extend([like, like])
    if consumer_type:
        sql += " AND c.consumer_type = ?"
        params.append(consumer_type)
    if area_id:
        sql += " AND c.area_id = ?"
        params.append(int(area_id))
    sql += " GROUP BY c.consumer_id, c.consumer_code, c.name, c.consumer_type, c.area_id, a.area_name, a.district, c.sanctioned_load_kw ORDER BY c.consumer_id DESC"
    return query_all(sql, tuple(params))


def get_consumer(consumer_id: int):
    return query_one(
        """
        SELECT c.*, a.area_name, a.district
        FROM consumers c
        JOIN areas a ON c.area_id = a.area_id
        WHERE c.consumer_id = ?
        """,
        (consumer_id,),
    )


def create_consumer(consumer_code: str, name: str, consumer_type: str, area_id: int, sanctioned_load_kw: float) -> int:
    return execute_write(
        """
        INSERT INTO consumers (consumer_code, name, consumer_type, area_id, sanctioned_load_kw)
        VALUES (?, ?, ?, ?, ?)
        """,
        (consumer_code.strip(), name.strip(), consumer_type, int(area_id), float(sanctioned_load_kw)),
    )


def update_consumer(consumer_id: int, name: str, consumer_type: str, area_id: int, sanctioned_load_kw: float):
    execute_write(
        """
        UPDATE consumers
        SET name = ?, consumer_type = ?, area_id = ?, sanctioned_load_kw = ?
        WHERE consumer_id = ?
        """,
        (name.strip(), consumer_type, int(area_id), float(sanctioned_load_kw), int(consumer_id)),
    )


def delete_consumer(consumer_id: int):
    execute_write("DELETE FROM consumers WHERE consumer_id = ?", (int(consumer_id),))


def list_areas():
    return query_all("SELECT * FROM areas ORDER BY area_name")
