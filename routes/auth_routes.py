from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for

from models.user import list_users, update_user_role_status
from services.audit_service import get_recent_audit_logs, log_audit
from services.auth_service import (
    authenticate_user,
    create_user,
    get_current_user,
    login_required,
    roles_required,
)

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login_page():
    if get_current_user():
        return redirect(url_for("dashboard.dashboard_page"))

    error = None
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        user = authenticate_user(email, password)
        if user:
            session.clear()
            session["user_id"] = user["user_id"]
            session["user_role"] = user["role"]
            session.permanent = True
            log_audit(user["user_id"], "LOGIN", "user", user["user_id"], f"User {user['email']} logged in")
            next_url = request.args.get("next") or url_for("dashboard.dashboard_page")
            if user["role"] == "inspector" and not request.args.get("next"):
                next_url = url_for("inspections.inspections_page")
            return redirect(next_url)
        error = "Invalid email or password, or account is inactive."

    return render_template("login.html", error=error)


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout_page():
    user = get_current_user()
    if user:
        log_audit(user["user_id"], "LOGOUT", "user", user["user_id"], "User logged out")
    session.clear()
    return redirect(url_for("auth.login_page"))


@auth_bp.route("/users", methods=["GET"])
@roles_required("admin")
def users_page():
    users = list_users()
    audit_logs = get_recent_audit_logs(50)
    return render_template("users.html", users=users, audit_logs=audit_logs)


# --- REST APIs ---

@auth_bp.route("/api/v1/auth/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    email = data.get("email", "")
    password = data.get("password", "")
    user = authenticate_user(email, password)
    if not user:
        return jsonify({"success": False, "message": "Invalid credentials"}), 401

    session.clear()
    session["user_id"] = user["user_id"]
    session["user_role"] = user["role"]
    session.permanent = True
    log_audit(user["user_id"], "API_LOGIN", "user", user["user_id"], f"API login {user['email']}")

    return jsonify({
        "success": True,
        "message": "Login successful",
        "user": user,
    })


@auth_bp.route("/api/v1/auth/logout", methods=["POST"])
@login_required
def api_logout():
    user = get_current_user()
    if user:
        log_audit(user["user_id"], "API_LOGOUT", "user", user["user_id"], "API logout")
    session.clear()
    return jsonify({"success": True, "message": "Logged out"})


@auth_bp.route("/api/v1/auth/profile", methods=["GET"])
@login_required
def api_profile():
    return jsonify({"success": True, "user": get_current_user()})


@auth_bp.route("/api/v1/users", methods=["GET", "POST"])
@roles_required("admin")
def api_users():
    current = get_current_user()
    if request.method == "GET":
        role = request.args.get("role")
        return jsonify({"success": True, "data": list_users(role)})

    data = request.get_json(silent=True) or {}
    name = data.get("name", "").strip()
    email = data.get("email", "").strip()
    password = data.get("password", "")
    role = data.get("role", "officer")

    if not name or not email or not password:
        return jsonify({"success": False, "error": "name, email, and password are required"}), 400
    try:
        new_id = create_user(name, email, password, role)
        log_audit(current["user_id"], "CREATE_USER", "user", new_id, f"Created {role} user {email}")
        return jsonify({"success": True, "user_id": new_id}), 201
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)}), 400


@auth_bp.route("/api/v1/users/<int:user_id>", methods=["PATCH"])
@roles_required("admin")
def api_update_user(user_id):
    current = get_current_user()
    data = request.get_json(silent=True) or {}
    role = data.get("role", "officer")
    status = data.get("status", "active")
    if role not in ("admin", "officer", "inspector") or status not in ("active", "inactive"):
        return jsonify({"success": False, "error": "Invalid role or status"}), 400
    update_user_role_status(user_id, role, status)
    log_audit(current["user_id"], "UPDATE_USER", "user", user_id, f"Updated role={role}, status={status}")
    return jsonify({"success": True, "message": "User updated"})
