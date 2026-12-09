import hmac
import secrets
from functools import wraps
from flask import abort, current_app, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import execute_write, query_one


def authenticate_user(email: str, password: str):
    """Verify email/password and return active user dict or None."""
    if not email or not password:
        return None
    user = query_one(
        "SELECT user_id, name, email, password_hash, role, status FROM users WHERE LOWER(email) = LOWER(?)",
        (email.strip(),),
    )
    if not user or user["status"] != "active":
        return None
    if not check_password_hash(user["password_hash"], password):
        return None
    return {
        "user_id": user["user_id"],
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
        "status": user["status"],
    }


def create_user(name: str, email: str, password: str, role: str = "officer") -> int:
    """Create a new user with hashed password."""
    if role not in ("admin", "officer", "inspector"):
        raise ValueError("Invalid role")
    return execute_write(
        "INSERT INTO users (name, email, password_hash, role, status) VALUES (?, ?, ?, ?, 'active')",
        (name.strip(), email.strip().lower(), generate_password_hash(password), role),
    )


def get_current_user():
    """Return currently logged-in user dict from session or None."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    return query_one(
        "SELECT user_id, name, email, role, status FROM users WHERE user_id = ? AND status = 'active'",
        (user_id,),
    )


def generate_csrf_token() -> str:
    """Generate and store a per-session CSRF token."""
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_hex(24)
    return session["_csrf_token"]


def validate_csrf():
    """Validate CSRF token on state-changing requests when WTF_CSRF_ENABLED is True."""
    if not current_app.config.get("WTF_CSRF_ENABLED", True):
        return True
    if request.method in ("GET", "HEAD", "OPTIONS", "TRACE"):
        return True
    if request.path == "/api/v1/auth/login":
        return True
    # Allow JSON API calls from authenticated session or explicit X-CSRFToken header
    token = session.get("_csrf_token")
    submitted = (
        request.form.get("csrf_token")
        or request.headers.get("X-CSRFToken")
        or request.headers.get("X-CSRF-Token")
    )
    if not token or not submitted or not hmac.compare_digest(str(token), str(submitted)):
        return False
    return True


def login_required(fn):
    """Require authenticated session; returns 401 JSON for /api/ routes or redirects to login."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            if request.path.startswith("/api/"):
                return jsonify({"success": False, "error": "Authentication required"}), 401
            return redirect(url_for("auth.login_page", next=request.path))
        return fn(*args, **kwargs)
    return wrapper


def roles_required(*allowed_roles):
    """Require user to have one of the allowed roles."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if not user:
                if request.path.startswith("/api/"):
                    return jsonify({"success": False, "error": "Authentication required"}), 401
                return redirect(url_for("auth.login_page", next=request.path))
            if user["role"] not in allowed_roles:
                if request.path.startswith("/api/"):
                    return jsonify({"success": False, "error": "Forbidden: insufficient role permissions"}), 403
                abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return decorator
