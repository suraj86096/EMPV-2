
from flask import Blueprint, request, jsonify, session
from database import get_db_connection
from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)
from functools import wraps


auth_bp = Blueprint("auth", __name__)


# Role-based authentication decorator
def role_required(*allowed_roles):

    def decorator(func):

        @wraps(func)
        def wrapper(*args, **kwargs):

            if "user_id" not in session:
                return jsonify({
                    "error": "Please login first"
                }), 401

            if session.get("role") not in allowed_roles:
                return jsonify({
                    "error": "Access denied"
                }), 403

            connection = get_db_connection()
            active_user = connection.execute(
                "SELECT is_active FROM users WHERE id = ?", (session["user_id"],)
            ).fetchone()
            connection.close()
            if not active_user or not active_user["is_active"]:
                session.clear()
                return jsonify({"error": "This account is disabled"}), 403

            return func(*args, **kwargs)

        return wrapper

    return decorator


# Student Registration

@auth_bp.route("/register", methods=["POST"])
def register():

    data = request.get_json(silent=True) or {}

    name = data.get("full_name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "").strip()
    department = data.get("department", "").strip()

    if not name or not email or not password:
        return jsonify({
            "error": "Name, email and password are required"
        }), 400

    if len(password) < 8:
        return jsonify({
            "error": "Password must contain at least 8 characters"
        }), 400

    password_hash = generate_password_hash(password)

    connection = get_db_connection()

    try:
        connection.execute("""
            INSERT INTO users
            (full_name, email, password_hash, role, department)
            VALUES (?, ?, ?, 'student', ?)
        """, (name, email, password_hash, department))

        connection.commit()

        return jsonify({
            "message": "Student registered successfully"
        }), 201

    except Exception as error:
        connection.rollback()

        return jsonify({
            "error": "Email already exists or invalid registration"
        }), 409

    finally:
        connection.close()


# Login API
@auth_bp.route("/login", methods=["POST"])
def login():

    data = request.get_json(silent=True) or {}

    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({
            "error": "Email and password are required"
        }), 400

    connection = get_db_connection()

    user = connection.execute("""
        SELECT * FROM users WHERE email = ? AND is_active = 1
    """, (email,)).fetchone()

    connection.close()

    if not user or not check_password_hash(
        user["password_hash"], password
    ):
        return jsonify({
            "error": "Invalid email or password"
        }), 401

    session.clear()

    session["user_id"] = user["id"]
    session["role"] = user["role"]

    return jsonify({
        "message": "Login successful",
        "user": {
            "id": user["id"],
            "name": user["full_name"],
            "email": user["email"],
            "role": user["role"]
        }
    }), 200


# Current logged-in user
@auth_bp.route("/me", methods=["GET"])
def current_user():

    if "user_id" not in session:
        return jsonify({
            "error": "Not logged in"
        }), 401

    connection = get_db_connection()

    user = connection.execute("""
        SELECT id, full_name, email, role, department
        FROM users WHERE id = ?
    """, (session["user_id"],)).fetchone()

    connection.close()

    if not user:
        session.clear()
        return jsonify({"error": "User not found"}), 404

    return jsonify(dict(user)), 200


@auth_bp.route("/profile", methods=["PUT"])
@role_required("admin", "examiner", "student")
def update_profile():
    data = request.get_json(silent=True) or {}
    name = str(data.get("full_name", "")).strip()
    department = str(data.get("department", "")).strip()
    if not name:
        return jsonify({"error": "Full name is required"}), 400
    connection = get_db_connection()
    connection.execute("UPDATE users SET full_name=?, department=? WHERE id=?",
                       (name, department, session["user_id"]))
    connection.commit()
    connection.close()
    return jsonify({"message": "Profile updated"}), 200


# Logout API
@auth_bp.route("/logout", methods=["POST"])
def logout():

    session.clear()

    return jsonify({
        "message": "Logout successful"
    }), 200


# Admin creates examiner
@auth_bp.route("/create-examiner", methods=["POST"])
@role_required("admin")
def create_examiner():

    data = request.get_json(silent=True) or {}

    name = data.get("full_name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "").strip()
    department = data.get("department", "").strip()

    if not name or not email or not password or not department:
        return jsonify({
            "error": "All fields are required"
        }), 400

    if len(password) < 8:
        return jsonify({
            "error": "Password must contain at least 8 characters"
        }), 400

    password_hash = generate_password_hash(password)

    connection = get_db_connection()

    try:
        connection.execute("""
            INSERT INTO users
            (full_name, email, password_hash, role, department)
            VALUES (?, ?, ?, 'examiner', ?)
        """, (name, email, password_hash, department))

        connection.commit()

        return jsonify({
            "message": "Examiner created successfully"
        }), 201

    except Exception:
        connection.rollback()

        return jsonify({
            "error": "Email already exists"
        }), 409

    finally:
        connection.close()
