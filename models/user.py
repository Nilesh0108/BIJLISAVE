from database.db import execute_write, query_all, query_one


def list_users(role: str | None = None):
    if role:
        return query_all(
            "SELECT user_id, name, email, role, status, created_at FROM users WHERE role = ? ORDER BY user_id",
            (role,),
        )
    return query_all("SELECT user_id, name, email, role, status, created_at FROM users ORDER BY user_id")


def get_user_by_id(user_id: int):
    return query_one(
        "SELECT user_id, name, email, role, status, created_at FROM users WHERE user_id = ?",
        (user_id,),
    )


def update_user_role_status(user_id: int, role: str, status: str):
    execute_write(
        "UPDATE users SET role = ?, status = ? WHERE user_id = ?",
        (role, status, user_id),
    )
