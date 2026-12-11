
from flask import Blueprint, request, jsonify
from database import get_db_connection
from routes.auth import role_required
from datetime import datetime
import sqlite3

admin_bp = Blueprint("admin", __name__)


# =====================================
# 1. ADMIN DASHBOARD STATISTICS
# =====================================

@admin_bp.route("/dashboard", methods=["GET"])
@role_required("admin")
def dashboard():
 
    connection = get_db_connection()

    stats = {
        "total_courses": connection.execute(
            "SELECT COUNT(*) FROM courses"
        ).fetchone()[0],

        "total_examinations": connection.execute(
            "SELECT COUNT(*) FROM examinations"
        ).fetchone()[0],

        "total_students": connection.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'student'"
        ).fetchone()[0],

        "total_examiners": connection.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'examiner'"
        ).fetchone()[0],

        "total_slots": connection.execute(
            "SELECT COUNT(*) FROM slots"
        ).fetchone()[0],

        "total_bookings": connection.execute(
            "SELECT COUNT(*) FROM bookings WHERE status != 'Cancelled'"
        ).fetchone()[0]
    }

    connection.close()

    return jsonify({
        "message": "Dashboard data fetched successfully",
        "statistics": stats
    }), 200


# =====================================
# 2. CREATE COURSE
# =====================================

@admin_bp.route("/courses", methods=["POST"])
@role_required("admin")
def create_course():

    data = request.get_json(silent=True) or {}

    course_code = data.get("course_code", "").strip().upper()
    course_name = data.get("course_name", "").strip()
    description = data.get("description", "").strip()

    if not course_code or not course_name:
        return jsonify({
            "error": "Course code and course name are required"
        }), 400

    connection = get_db_connection()

    try:
        cursor = connection.execute("""
            INSERT INTO courses
            (course_code, course_name, description, created_by)
            VALUES (?, ?, ?, ?)
        """, (
            course_code,
            course_name,
            description,
            request_user_id()
        ))

        connection.commit()

        return jsonify({
            "message": "Course created successfully",
            "course_id": cursor.lastrowid
        }), 201

    except sqlite3.IntegrityError:
        connection.rollback()

        return jsonify({
            "error": "Course code already exists or invalid creator"
        }), 409

    finally:
        connection.close()


# =====================================
# 3. GET ALL COURSES
# =====================================

@admin_bp.route("/courses", methods=["GET"])
@role_required("admin")
def get_courses():

    connection = get_db_connection()

    courses = connection.execute("""
        SELECT * FROM courses
        ORDER BY id DESC
    """).fetchall()

    connection.close()

    return jsonify({
        "courses": [dict(course) for course in courses]
    }), 200


# =====================================
# 4. GET SINGLE COURSE
# =====================================

@admin_bp.route("/courses/<int:course_id>", methods=["GET"])
@role_required("admin")
def get_course(course_id):

    connection = get_db_connection()

    course = connection.execute("""
        SELECT * FROM courses WHERE id = ?
    """, (course_id,)).fetchone()

    connection.close()

    if not course:
        return jsonify({"error": "Course not found"}), 404

    return jsonify(dict(course)), 200


# =====================================
# 5. UPDATE COURSE
# =====================================

@admin_bp.route("/courses/<int:course_id>", methods=["PUT"])
@role_required("admin")
def update_course(course_id):

    data = request.get_json(silent=True) or {}

    course_name = data.get("course_name", "").strip()
    description = data.get("description", "").strip()
    status = data.get("status", "").strip().lower()

    if not course_name or status not in ("active", "inactive"):
        return jsonify({
            "error": "Valid course name and status are required"
        }), 400

    connection = get_db_connection()

    cursor = connection.execute("""
        UPDATE courses
        SET course_name = ?,
            description = ?,
            status = ?
        WHERE id = ?
    """, (course_name, description, status, course_id))

    connection.commit()
    updated = cursor.rowcount
    connection.close()

    if updated == 0:
        return jsonify({"error": "Course not found"}), 404

    return jsonify({
        "message": "Course updated successfully"
    }), 200


# =====================================
# 6. DELETE COURSE
# =====================================

@admin_bp.route("/courses/<int:course_id>", methods=["DELETE"])
@role_required("admin")
def delete_course(course_id):

    connection = get_db_connection()

    try:
        cursor = connection.execute("""
            DELETE FROM courses WHERE id = ?
        """, (course_id,))

        if cursor.rowcount == 0:
            connection.close()
            return jsonify({"error": "Course not found"}), 404

        connection.commit()
        connection.close()

        return jsonify({
            "message": "Course deleted successfully"
        }), 200

    except sqlite3.IntegrityError:
        connection.rollback()
        connection.close()

        return jsonify({
            "error": "Cannot delete course because examinations are linked to it"
        }), 409




# =====================================
# HELPER: VALIDATE EXAMINATION DATA
# =====================================

def validate_exam_data(data):

    course_id = data.get("course_id")
    exam_name = data.get("exam_name", "").strip()
    exam_type = data.get("exam_type", "")
    duration = data.get("duration")
    maximum_marks = data.get("maximum_marks")

    slot_start = data.get("slot_creation_start")
    slot_end = data.get("slot_creation_end")
    booking_start = data.get("booking_start")
    booking_end = data.get("booking_end")

    allowed_types = [
        "Viva",
        "Practical",
        "Project Demo",
        "Assessment"
    ]

    if not all([
        course_id,
        exam_name,
        exam_type,
        duration,
        maximum_marks,
        slot_start,
        slot_end,
        booking_start,
        booking_end
    ]):
        return None, "All examination fields are required"

    if exam_type not in allowed_types:
        return None, "Invalid examination type"

    try:
        course_id = int(course_id)
        duration = int(duration)
        maximum_marks = float(maximum_marks)

        dates = [
            datetime.fromisoformat(slot_start),
            datetime.fromisoformat(slot_end),
            datetime.fromisoformat(booking_start),
            datetime.fromisoformat(booking_end)
        ]

    except (ValueError, TypeError):
        return None, "Invalid course ID, duration, marks or date format"

    if course_id <= 0 or duration <= 0 or maximum_marks <= 0:
        return None, "Course ID, duration and marks must be positive"

    if dates[0] >= dates[1]:
        return None, "Slot creation end must be after its start"

    if dates[2] >= dates[3]:
        return None, "Booking end must be after its start"

    if dates[1] > dates[2]:
        return None, "Booking must start after slot creation ends"

    return {
        "course_id": course_id,
        "exam_name": exam_name,
        "exam_type": exam_type,
        "duration": duration,
        "maximum_marks": maximum_marks,
        "slot_creation_start": slot_start,
        "slot_creation_end": slot_end,
        "booking_start": booking_start,
        "booking_end": booking_end,
        "instructions": data.get("instructions", "").strip()
    }, None


# =====================================
# 1. CREATE EXAMINATION
# =====================================

@admin_bp.route("/examinations", methods=["POST"])
@role_required("admin")
def create_examination():

    data = request.get_json(silent=True) or {}

    exam, error = validate_exam_data(data)

    if error:
        return jsonify({"error": error}), 400

    connection = get_db_connection()

    course = connection.execute("""
        SELECT id FROM courses
        WHERE id = ? AND status = 'active'
    """, (exam["course_id"],)).fetchone()

    if not course:
        connection.close()
        return jsonify({
            "error": "Active course not found"
        }), 404

    cursor = connection.execute("""
        INSERT INTO examinations (
            course_id,
            exam_name,
            exam_type,
            duration,
            maximum_marks,
            slot_creation_start,
            slot_creation_end,
            booking_start,
            booking_end,
            instructions
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        exam["course_id"],
        exam["exam_name"],
        exam["exam_type"],
        exam["duration"],
        exam["maximum_marks"],
        exam["slot_creation_start"],
        exam["slot_creation_end"],
        exam["booking_start"],
        exam["booking_end"],
        exam["instructions"]
    ))

    connection.commit()
    exam_id = cursor.lastrowid
    connection.close()

    return jsonify({
        "message": "Examination created successfully",
        "examination_id": exam_id
    }), 201


# =====================================
# 2. GET ALL EXAMINATIONS
# =====================================

@admin_bp.route("/examinations", methods=["GET"])
@role_required("admin")
def get_examinations():

    connection = get_db_connection()

    course_id = request.args.get("course_id")

    query = """
        SELECT
            e.*,
            c.course_code,
            c.course_name
        FROM examinations e
        JOIN courses c ON e.course_id = c.id
    """

    if course_id:
        try:
            course_id = int(course_id)
        except ValueError:
            connection.close()
            return jsonify({"error": "Invalid course ID"}), 400

        query += " WHERE e.course_id = ?"
        examinations = connection.execute(
            query + " ORDER BY e.id DESC",
            (course_id,)
        ).fetchall()
    else:
        examinations = connection.execute(
            query + " ORDER BY e.id DESC"
        ).fetchall()

    connection.close()

    return jsonify({
        "examinations": [
            dict(exam) for exam in examinations
        ]
    }), 200


# =====================================
# 3. GET SINGLE EXAMINATION
# =====================================

@admin_bp.route("/examinations/<int:exam_id>", methods=["GET"])
@role_required("admin")
def get_examination(exam_id):

    connection = get_db_connection()

    exam = connection.execute("""
        SELECT e.*, c.course_code, c.course_name
        FROM examinations e
        JOIN courses c ON e.course_id = c.id
        WHERE e.id = ?
    """, (exam_id,)).fetchone()

    connection.close()

    if not exam:
        return jsonify({
            "error": "Examination not found"
        }), 404

    return jsonify(dict(exam)), 200


# =====================================
# 4. UPDATE EXAMINATION
# =====================================

@admin_bp.route("/examinations/<int:exam_id>", methods=["PUT"])
@role_required("admin")
def update_examination(exam_id):

    data = request.get_json(silent=True) or {}

    exam, error = validate_exam_data(data)

    if error:
        return jsonify({"error": error}), 400

    allowed_statuses = [
        "Draft",
        "Slot Creation",
        "Booking Open",
        "Closed",
        "Completed"
    ]

    status = data.get("status", "Draft")

    if status not in allowed_statuses:
        return jsonify({
            "error": "Invalid examination status"
        }), 400

    connection = get_db_connection()

    existing = connection.execute("""
        SELECT id FROM examinations WHERE id = ?
    """, (exam_id,)).fetchone()

    if not existing:
        connection.close()
        return jsonify({
            "error": "Examination not found"
        }), 404

    course = connection.execute("""
        SELECT id FROM courses
        WHERE id = ? AND status = 'active'
    """, (exam["course_id"],)).fetchone()

    if not course:
        connection.close()
        return jsonify({
            "error": "Active course not found"
        }), 404

    connection.execute("""
        UPDATE examinations
        SET course_id = ?,
            exam_name = ?,
            exam_type = ?,
            duration = ?,
            maximum_marks = ?,
            slot_creation_start = ?,
            slot_creation_end = ?,
            booking_start = ?,
            booking_end = ?,
            instructions = ?,
            status = ?
        WHERE id = ?
    """, (
        exam["course_id"],
        exam["exam_name"],
        exam["exam_type"],
        exam["duration"],
        exam["maximum_marks"],
        exam["slot_creation_start"],
        exam["slot_creation_end"],
        exam["booking_start"],
        exam["booking_end"],
        exam["instructions"],
        status,
        exam_id
    ))

    connection.commit()
    connection.close()

    return jsonify({
        "message": "Examination updated successfully"
    }), 200


# =====================================
# 5. DELETE EXAMINATION
# =====================================

@admin_bp.route("/examinations/<int:exam_id>", methods=["DELETE"])
@role_required("admin")
def delete_examination(exam_id):

    connection = get_db_connection()

    try:
        cursor = connection.execute("""
            DELETE FROM examinations
            WHERE id = ?
        """, (exam_id,))

        if cursor.rowcount == 0:
            connection.close()
            return jsonify({
                "error": "Examination not found"
            }), 404

        connection.commit()
        connection.close()

        return jsonify({
            "message": "Examination deleted successfully"
        }), 200

    except sqlite3.IntegrityError:
        connection.rollback()
        connection.close()

        return jsonify({
            "error": "Cannot delete examination because slots or bookings are linked to it"
        }), 409


# Helper: get logged-in admin ID
def request_user_id():
    from flask import session
    return session["user_id"]
