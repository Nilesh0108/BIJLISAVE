from database.db import execute_write, query_all


def log_audit(user_id, action: str, entity_type: str | None = None, entity_id=None, details: str | None = None):
    """Record an auditable user or system action in audit_logs."""
    try:
        execute_write(
            """
            INSERT INTO audit_logs (user_id, action, entity_type, entity_id, details)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, action, entity_type, str(entity_id) if entity_id is not None else None, details),
        )
    except Exception:
        # Audit logging should not crash primary business flow if DB is read-only
        pass


def get_recent_audit_logs(limit: int = 50):
    """Fetch recent audit log entries with user names."""
    return query_all(
        """
        SELECT l.log_id, l.user_id, u.name AS user_name, u.role,
               l.action, l.entity_type, l.entity_id, l.details, l.timestamp
        FROM audit_logs l
        LEFT JOIN users u ON l.user_id = u.user_id
        ORDER BY l.log_id DESC
        LIMIT ?
        """,
        (int(limit),),
    )
