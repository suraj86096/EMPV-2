
import sqlite3
from config import DATABASE_PATH, ADMIN_EMAIL, ADMIN_PASSWORD
from werkzeug.security import generate_password_hash


def get_db_connection():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():

    connection = get_db_connection()
    cursor = connection.cursor()

    # 1. USERS TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK (
                role IN ('admin', 'examiner', 'student')
            ),
            department TEXT,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    user_columns = {row[1] for row in cursor.execute("PRAGMA table_info(users)")}
    if "is_active" not in user_columns:
        cursor.execute("ALTER TABLE users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")

    # Only one admin allowed
    cursor.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS
        one_admin_only
        ON users(role)
        WHERE role = 'admin'
    """)

    # 2. COURSES TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS courses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_code TEXT UNIQUE NOT NULL,
            course_name TEXT NOT NULL,
            description TEXT,
            status TEXT DEFAULT 'active'
                CHECK(status IN ('active', 'inactive')),
            created_by INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (created_by)
                REFERENCES users(id)
        )
    """)

    # 3. EXAMINATIONS TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS examinations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL,
            exam_name TEXT NOT NULL,
            exam_type TEXT NOT NULL CHECK (
                exam_type IN (
                    'Viva',
                    'Practical',
                    'Project Demo',
                    'Assessment'
                )
            ),
            duration INTEGER NOT NULL,
            maximum_marks REAL NOT NULL,
            slot_creation_start TEXT NOT NULL,
            slot_creation_end TEXT NOT NULL,
            booking_start TEXT NOT NULL,
            booking_end TEXT NOT NULL,
            slot_creation_open INTEGER NOT NULL DEFAULT 1 CHECK (slot_creation_open IN (0,1)),
            booking_open INTEGER NOT NULL DEFAULT 1 CHECK (booking_open IN (0,1)),
            results_published INTEGER NOT NULL DEFAULT 0 CHECK (results_published IN (0,1)),
            instructions TEXT,

            status TEXT DEFAULT 'Draft' CHECK (
                status IN (
                    'Draft',
                    'Slot Creation',
                    'Booking Open',
                    'Closed',
                    'Completed'
                )
            ),

            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (course_id)
                REFERENCES courses(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS examiner_assignments (
            examination_id INTEGER NOT NULL,
            examiner_id INTEGER NOT NULL,
            assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (examination_id, examiner_id),
            FOREIGN KEY (examination_id) REFERENCES examinations(id) ON DELETE CASCADE,
            FOREIGN KEY (examiner_id) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    existing_columns = {row[1] for row in cursor.execute("PRAGMA table_info(examinations)")}
    if "slot_creation_open" not in existing_columns:
        cursor.execute("ALTER TABLE examinations ADD COLUMN slot_creation_open INTEGER NOT NULL DEFAULT 1")
    if "booking_open" not in existing_columns:
        cursor.execute("ALTER TABLE examinations ADD COLUMN booking_open INTEGER NOT NULL DEFAULT 1")
    if "results_published" not in existing_columns:
        cursor.execute("ALTER TABLE examinations ADD COLUMN results_published INTEGER NOT NULL DEFAULT 0")

    # 4. RUBRICS TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS rubrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            examination_id INTEGER NOT NULL,
            criterion_name TEXT NOT NULL,
            maximum_marks REAL NOT NULL,
            weightage REAL DEFAULT 0,
            description TEXT,

            FOREIGN KEY (examination_id)
                REFERENCES examinations(id)
                ON DELETE CASCADE,

            UNIQUE (examination_id, criterion_name)
        )
    """)

    # 5. EXAMINATION SLOTS TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS slots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            examination_id INTEGER NOT NULL,
            examiner_id INTEGER NOT NULL,
            exam_date TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            maximum_capacity INTEGER NOT NULL
                CHECK(maximum_capacity > 0),
            meeting_link TEXT,

            status TEXT DEFAULT 'Available' CHECK (
                status IN (
                    'Available',
                    'Full',
                    'Cancelled',
                    'Completed'
                )
            ),

            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (examination_id)
                REFERENCES examinations(id),

            FOREIGN KEY (examiner_id)
                REFERENCES users(id),

            UNIQUE(id, examination_id)
        )
    """)

    # 6. BOOKINGS TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            examination_id INTEGER NOT NULL,
            slot_id INTEGER NOT NULL,
            booking_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            status TEXT DEFAULT 'Booked' CHECK (
                status IN (
                    'Booked',
                    'Cancelled',
                    'Completed'
                )
            ),

            FOREIGN KEY (student_id)
                REFERENCES users(id),

            FOREIGN KEY (examination_id)
                REFERENCES examinations(id),

            FOREIGN KEY (slot_id, examination_id)
                REFERENCES slots(id, examination_id)
        )
    """)

    # One active booking per student per examination
    cursor.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS
        one_active_booking_per_exam
        ON bookings(student_id, examination_id)
        WHERE status != 'Cancelled'
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS booking_changes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            booking_id INTEGER NOT NULL,
            previous_slot_id INTEGER NOT NULL,
            new_slot_id INTEGER NOT NULL,
            changed_by INTEGER NOT NULL,
            changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (booking_id) REFERENCES bookings(id),
            FOREIGN KEY (previous_slot_id) REFERENCES slots(id),
            FOREIGN KEY (new_slot_id) REFERENCES slots(id),
            FOREIGN KEY (changed_by) REFERENCES users(id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS slot_examiner_changes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slot_id INTEGER NOT NULL,
            previous_examiner_id INTEGER NOT NULL,
            new_examiner_id INTEGER NOT NULL,
            changed_by INTEGER NOT NULL,
            changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (slot_id) REFERENCES slots(id),
            FOREIGN KEY (previous_examiner_id) REFERENCES users(id),
            FOREIGN KEY (new_examiner_id) REFERENCES users(id),
            FOREIGN KEY (changed_by) REFERENCES users(id)
        )
    """)

    # 7. EVALUATIONS TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS evaluations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            booking_id INTEGER NOT NULL UNIQUE,
            student_id INTEGER NOT NULL,
            examiner_id INTEGER NOT NULL,
            total_marks REAL DEFAULT 0,
            remarks TEXT,

            status TEXT DEFAULT 'Pending' CHECK (
                status IN ('Pending', 'Submitted')
            ),

            evaluation_date TIMESTAMP,

            FOREIGN KEY (booking_id)
                REFERENCES bookings(id),

            FOREIGN KEY (student_id)
                REFERENCES users(id),

            FOREIGN KEY (examiner_id)
                REFERENCES users(id)
        )
    """)

    # 8. EVALUATION DETAILS TABLE
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS evaluation_details (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            evaluation_id INTEGER NOT NULL,
            rubric_id INTEGER NOT NULL,
            marks_obtained REAL NOT NULL,

            FOREIGN KEY (evaluation_id)
                REFERENCES evaluations(id)
                ON DELETE CASCADE,

            FOREIGN KEY (rubric_id)
                REFERENCES rubrics(id),

            UNIQUE(evaluation_id, rubric_id)
        )
    """)

    # Useful indexes for searches
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_examination_course
        ON examinations(course_id)
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_slots_examiner
        ON slots(examiner_id)
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_bookings_student
        ON bookings(student_id)
    """)

    cursor.execute("""
        INSERT OR IGNORE INTO examiner_assignments(examination_id, examiner_id)
        SELECT DISTINCT examination_id, examiner_id FROM slots
    """)

    connection.commit()
    admin = connection.execute("SELECT id FROM users WHERE role = 'admin'").fetchone()
    if not admin:
        connection.execute("""INSERT INTO users (full_name,email,password_hash,role,department)
            VALUES (?,?,?,?,?)""", ("System Admin", ADMIN_EMAIL,
            generate_password_hash(ADMIN_PASSWORD), "admin", "Administration"))
        connection.commit()
    connection.close()
    print("Database initialized; default admin is ready.")
