import sqlite3
from datetime import datetime
from flask import Blueprint, jsonify, request, session
from werkzeug.security import generate_password_hash
from database import get_db_connection
from routes.auth import role_required
from cache import get_json, set_json, available as redis_available
from celery_app import celery
from flask import send_file
from pathlib import Path

portal_bp = Blueprint("portal", __name__)

def body(): return request.get_json(silent=True) or {}

@portal_bp.get("/examinations")
@role_required("admin", "examiner", "student")
def examinations():
    cache_key=f"emp:examinations:{session['role']}:{session.get('user_id') if session['role']=='examiner' else 'all'}"
    cached=get_json(cache_key)
    if cached is not None: return jsonify(examinations=cached,cache="hit")
    db=get_db_connection()
    if session["role"]=="examiner":
        rows=db.execute("""SELECT DISTINCT e.*,c.course_code,c.course_name FROM examinations e JOIN courses c ON c.id=e.course_id JOIN examiner_assignments a ON a.examination_id=e.id WHERE a.examiner_id=? ORDER BY e.id DESC""",(session["user_id"],)).fetchall()
    elif session["role"]=="student": rows=db.execute("""SELECT e.*,c.course_code,c.course_name FROM examinations e JOIN courses c ON c.id=e.course_id WHERE c.status='active' AND e.status!='Completed' AND e.results_published=0 ORDER BY e.id DESC""").fetchall()
    else: rows=db.execute("""SELECT e.*,c.course_code,c.course_name FROM examinations e JOIN courses c ON c.id=e.course_id ORDER BY e.id DESC""").fetchall()
    db.close(); result=[dict(r) for r in rows]
    set_json(cache_key,result,180)
    return jsonify(examinations=result,cache="miss",redis_available=redis_available)

@portal_bp.get("/cache-status")
@role_required("admin")
def cache_status(): return jsonify(redis_available=redis_available, message="Redis cache connected" if redis_available else "Redis unavailable; requests use SQLite directly")

@portal_bp.post("/exports")
@role_required("student")
def request_export():
    try: task=__import__("jobs.tasks",fromlist=["export_history"]).export_history.delay(session["user_id"])
    except Exception: return jsonify(error="Redis/Celery is unavailable; the export was not queued"),503
    return jsonify(task_id=task.id,status="queued",message="Export queued"),202

@portal_bp.get("/exports/<task_id>")
@role_required("student")
def export_status(task_id):
    try: task=celery.AsyncResult(task_id); state=task.state
    except Exception: return jsonify(error="Redis/Celery is unavailable; task status cannot be checked"),503
    if state!="SUCCESS": return jsonify(task_id=task_id,status=state.lower())
    path=Path(task.result).resolve(); allowed=(Path(__file__).resolve().parent.parent.parent/"exports").resolve()
    if allowed not in path.parents or not path.is_file(): return jsonify(error="Export file is unavailable"),404
    return jsonify(task_id=task_id,status="ready",download_url=f"/api/exports/{task_id}/download")

@portal_bp.get("/exports/<task_id>/download")
@role_required("student")
def download_export(task_id):
    try: task=celery.AsyncResult(task_id); state=task.state
    except Exception: return jsonify(error="Redis/Celery is unavailable; export status cannot be checked"),503
    if state!="SUCCESS": return jsonify(error="Export is not ready"),409
    path=Path(task.result).resolve(); allowed=(Path(__file__).resolve().parent.parent.parent/"exports").resolve()
    if allowed not in path.parents or not path.is_file(): return jsonify(error="Export file is unavailable"),404
    # Export task IDs are only issued to the requesting authenticated student; ensure ownership by filename.
    if not path.name.startswith(f"history-{session['user_id']}-"): return jsonify(error="Access denied"),403
    return send_file(path,as_attachment=True,download_name="examination-history.csv")

@portal_bp.get("/courses")
@role_required("admin", "examiner", "student")
def courses():
    db=get_db_connection(); rows=db.execute("SELECT * FROM courses ORDER BY course_name").fetchall(); db.close(); return jsonify(courses=[dict(r) for r in rows])

@portal_bp.route("/rubrics/<int:exam_id>",methods=["GET","POST"])
@role_required("admin", "examiner", "student")
def rubric(exam_id):
    db=get_db_connection()
    if request.method=="GET":
        key=f"emp:rubrics:{exam_id}"; cached=get_json(key)
        if cached is not None: db.close(); return jsonify(rubrics=cached,cache="hit")
        rows=db.execute("SELECT * FROM rubrics WHERE examination_id=? ORDER BY id",(exam_id,)).fetchall(); db.close(); result=[dict(r) for r in rows]; set_json(key,result,300); return jsonify(rubrics=result,cache="miss",redis_available=redis_available)
    if session.get("role")!="admin": db.close(); return jsonify(error="Admin access required"),403
    d=body(); name=str(d.get("criterion_name","")).strip()
    try: maximum=float(d.get("maximum_marks",0)); weight=float(d.get("weightage",0))
    except (ValueError,TypeError): db.close(); return jsonify(error="Marks must be numeric"),400
    if not name or maximum<=0: db.close(); return jsonify(error="Criterion and positive maximum marks are required"),400
    try:
        cur=db.execute("INSERT INTO rubrics(examination_id,criterion_name,maximum_marks,weightage,description) VALUES(?,?,?,?,?)",(exam_id,name,maximum,weight,d.get("description",""))); db.commit(); return jsonify(id=cur.lastrowid),201
    except sqlite3.IntegrityError: db.rollback(); return jsonify(error="Examination not found or criterion already exists"),409
    finally: db.close()

@portal_bp.route("/rubrics/item/<int:rubric_id>",methods=["PUT","DELETE"])
@role_required("admin")
def rubric_item(rubric_id):
    db=get_db_connection()
    if request.method=="DELETE":
        try:
            cur=db.execute("DELETE FROM rubrics WHERE id=?",(rubric_id,)); db.commit(); db.close(); return (jsonify(message="Rubric removed"),200) if cur.rowcount else (jsonify(error="Not found"),404)
        except sqlite3.IntegrityError:
            db.rollback(); db.close(); return jsonify(error="Rubric has submitted evaluation history and cannot be removed"),409
    d=body();
    try:
        name=str(d["criterion_name"]).strip(); maximum=float(d["maximum_marks"]); weight=float(d.get("weightage",0))
        if not name or maximum<=0 or weight<0: raise ValueError()
        if db.execute("SELECT 1 FROM evaluation_details WHERE rubric_id=?",(rubric_id,)).fetchone(): db.close(); return jsonify(error="Rubric is part of submitted evaluation history and is locked"),409
        cur=db.execute("UPDATE rubrics SET criterion_name=?,maximum_marks=?,weightage=?,description=? WHERE id=?",(name,maximum,weight,d.get("description",""),rubric_id)); db.commit()
        return (jsonify(message="Rubric updated"),200) if cur.rowcount else (jsonify(error="Rubric not found"),404)
    except (KeyError,ValueError): return jsonify(error="Invalid rubric data"),400
    finally: db.close()

@portal_bp.post("/examiners")
@role_required("admin")
def add_examiner():
    d=body(); name=str(d.get("full_name","")).strip(); email=str(d.get("email","")).lower().strip(); password=d.get("password",""); dept=str(d.get("department","")).strip()
    if not name or not email or len(password)<8 or not dept: return jsonify(error="Name, email, department and password (8+ chars) are required"),400
    db=get_db_connection()
    try: cur=db.execute("INSERT INTO users(full_name,email,password_hash,role,department) VALUES(?,?,?,'examiner',?)",(name,email,generate_password_hash(password),dept)); db.commit(); return jsonify(id=cur.lastrowid,message="Examiner created"),201
    except sqlite3.IntegrityError: db.rollback(); return jsonify(error="Email already exists"),409
    finally: db.close()

@portal_bp.put("/users/<int:user_id>")
@role_required("admin")
def update_account(user_id):
    d=body(); name=str(d.get("full_name","")).strip(); department=str(d.get("department","")).strip(); password=d.get("password","")
    if not name or (password and len(password)<8): return jsonify(error="Name and an optional password of 8+ characters are required"),400
    db=get_db_connection(); user=db.execute("SELECT id,role FROM users WHERE id=? AND role IN ('student','examiner')",(user_id,)).fetchone()
    if not user: db.close(); return jsonify(error="Student or examiner not found"),404
    is_active=d.get("is_active",True)
    if is_active not in (True,False,0,1): db.close(); return jsonify(error="is_active must be boolean"),400
    if password:
        from werkzeug.security import generate_password_hash
        db.execute("UPDATE users SET full_name=?,department=?,password_hash=?,is_active=? WHERE id=?",(name,department,generate_password_hash(password),int(is_active),user_id))
    else: db.execute("UPDATE users SET full_name=?,department=?,is_active=? WHERE id=?",(name,department,int(is_active),user_id))
    db.commit(); db.close(); return jsonify(message="Account updated")

@portal_bp.delete("/users/<int:user_id>")
@role_required("admin")
def delete_examiner(user_id):
    db=get_db_connection(); user=db.execute("SELECT id FROM users WHERE id=? AND role='examiner'",(user_id,)).fetchone()
    if not user: db.close(); return jsonify(error="Examiner not found"),404
    try:
        db.execute("DELETE FROM users WHERE id=?",(user_id,)); db.commit(); db.close(); return jsonify(message="Examiner removed")
    except sqlite3.IntegrityError:
        db.rollback(); db.close(); return jsonify(error="Examiner has slot or evaluation history and cannot be removed"),409

@portal_bp.route("/examinations/<int:exam_id>/examiners", methods=["GET", "POST"])
@role_required("admin")
def assign_examiner(exam_id):
    db=get_db_connection()
    if request.method=="GET":
        rows=db.execute("SELECT a.examiner_id,u.full_name,u.email,u.department FROM examiner_assignments a JOIN users u ON u.id=a.examiner_id WHERE a.examination_id=? ORDER BY u.full_name",(exam_id,)).fetchall(); db.close(); return jsonify(examiners=[dict(r) for r in rows])
    d=body()
    try: examiner_id=int(d.get("examiner_id"))
    except (TypeError,ValueError): db.close(); return jsonify(error="Valid examiner_id is required"),400
    if not db.execute("SELECT id FROM examinations WHERE id=?",(exam_id,)).fetchone(): db.close(); return jsonify(error="Examination not found"),404
    if not db.execute("SELECT id FROM users WHERE id=? AND role='examiner'",(examiner_id,)).fetchone(): db.close(); return jsonify(error="Examiner not found"),404
    db.execute("INSERT OR IGNORE INTO examiner_assignments(examination_id,examiner_id) VALUES(?,?)",(exam_id,examiner_id)); db.commit(); db.close(); return jsonify(message="Examiner assigned"),201

@portal_bp.delete("/examinations/<int:exam_id>/examiners/<int:examiner_id>")
@role_required("admin")
def unassign_examiner(exam_id, examiner_id):
    db=get_db_connection()
    pending=db.execute("SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.examination_id=? AND s.examiner_id=? AND b.status='Booked'",(exam_id,examiner_id)).fetchone()[0]
    if pending: db.close(); return jsonify(error="Evaluate, cancel or reschedule this examiner's active bookings first"),409
    cur=db.execute("DELETE FROM examiner_assignments WHERE examination_id=? AND examiner_id=?",(exam_id,examiner_id)); db.commit(); db.close()
    return (jsonify(message="Examiner unassigned"),200) if cur.rowcount else (jsonify(error="Assignment not found"),404)

@portal_bp.get("/assignments")
@role_required("admin")
def assignments():
    db=get_db_connection(); rows=db.execute("""SELECT a.examination_id,e.exam_name,a.examiner_id,u.full_name AS examiner_name,u.email FROM examiner_assignments a JOIN examinations e ON e.id=a.examination_id JOIN users u ON u.id=a.examiner_id ORDER BY e.exam_name,u.full_name""").fetchall(); db.close(); return jsonify(assignments=[dict(r) for r in rows])

@portal_bp.put("/examinations/<int:exam_id>/windows")
@role_required("admin")
def update_windows(exam_id):
    d=body(); slot_open=d.get("slot_creation_open"); booking_open=d.get("booking_open")
    if slot_open not in (True,False,0,1) or booking_open not in (True,False,0,1): return jsonify(error="Both window flags must be boolean"),400
    db=get_db_connection(); cur=db.execute("UPDATE examinations SET slot_creation_open=?,booking_open=? WHERE id=?",(int(slot_open),int(booking_open),exam_id)); db.commit(); db.close()
    return (jsonify(message="Examination windows updated"),200) if cur.rowcount else (jsonify(error="Examination not found"),404)

@portal_bp.get("/users")
@role_required("admin")
def users():
    role=request.args.get("role"); term=request.args.get("q","%")
    db=get_db_connection(); rows=db.execute("SELECT id,full_name,email,role,department,is_active,created_at FROM users WHERE (? IS NULL OR role=?) AND (full_name LIKE ? OR email LIKE ?) ORDER BY role,full_name",(role,role,f"%{term}%",f"%{term}%")).fetchall(); db.close(); return jsonify(users=[dict(r) for r in rows])

@portal_bp.route("/slots",methods=["GET","POST"])
@role_required("admin","examiner","student")
def slots():
    db=get_db_connection()
    if request.method=="GET":
        exam=request.args.get("examination_id"); where="WHERE s.status='Available' AND e.booking_open=1 AND e.status!='Completed' AND e.results_published=0" if session["role"]=="student" else "WHERE s.examiner_id=?" if session["role"]=="examiner" else ""; params=[session["user_id"]] if session["role"]=="examiner" else []
        if exam: where += (" AND" if where else "WHERE")+" s.examination_id=?"; params.append(exam)
        key=f"emp:schedule:{session['role']}:{exam or 'all'}"; cached=get_json(key)
        if cached is not None: db.close(); return jsonify(slots=cached,cache="hit")
        rows=db.execute("""SELECT s.*,e.exam_name,e.booking_start,e.booking_end,e.booking_open,u.full_name AS examiner_name,(s.maximum_capacity-(SELECT COUNT(*) FROM bookings b WHERE b.slot_id=s.id AND b.status!='Cancelled')) AS available_seats FROM slots s JOIN examinations e ON e.id=s.examination_id JOIN users u ON u.id=s.examiner_id """+where+" ORDER BY s.exam_date,s.start_time",params).fetchall(); db.close(); result=[dict(r) for r in rows]
        if session["role"]=="student":
            now=datetime.now(); result=[r for r in result if r["booking_open"] and datetime.fromisoformat(r["booking_start"])<=now<=datetime.fromisoformat(r["booking_end"])]
        set_json(key,result,90); return jsonify(slots=result,cache="miss",redis_available=redis_available)
    if session["role"] not in ("admin","examiner"): db.close(); return jsonify(error="Examiner access required"),403
    d=body(); uid=session["user_id"]
    try:
        exam=int(d["examination_id"]); cap=int(d.get("maximum_capacity",1)); day=d["exam_date"]; start=d["start_time"]; end=d["end_time"]
        if cap<1 or datetime.fromisoformat(f"{day}T{start}")>=datetime.fromisoformat(f"{day}T{end}"): raise ValueError()
    except (KeyError,ValueError,TypeError): db.close(); return jsonify(error="Valid exam, date, time and capacity are required"),400
    e=db.execute("SELECT * FROM examinations WHERE id=?",(exam,)).fetchone(); now=datetime.now();
    if not e: db.close(); return jsonify(error="Examination not found"),404
    if e["status"]=="Completed" or e["results_published"]: db.close(); return jsonify(error="Completed examinations cannot accept new slots"),409
    if session["role"]=="examiner" and (not e["slot_creation_open"] or not (datetime.fromisoformat(e["slot_creation_start"])<=now<=datetime.fromisoformat(e["slot_creation_end"]))): db.close(); return jsonify(error="Slot creation is closed or outside the configured window"),403
    examiner=d.get("examiner_id",uid) if session["role"]=="admin" else uid
    if session["role"]=="admin" and d.get("examiner_id"):
        try: examiner=int(d["examiner_id"])
        except (ValueError,TypeError): db.close(); return jsonify(error="Invalid examiner"),400
    if session["role"]=="admin" and not db.execute("SELECT id FROM users WHERE id=? AND role='examiner'",(examiner,)).fetchone(): db.close(); return jsonify(error="Select a valid examiner"),400
    if not db.execute("SELECT 1 FROM examiner_assignments WHERE examination_id=? AND examiner_id=?",(exam,examiner)).fetchone():
        if session["role"]=="admin": db.execute("INSERT OR IGNORE INTO examiner_assignments(examination_id,examiner_id) VALUES(?,?)",(exam,examiner))
        else: db.close(); return jsonify(error="You are not assigned to this examination"),403
    cur=db.execute("INSERT INTO slots(examination_id,examiner_id,exam_date,start_time,end_time,maximum_capacity,meeting_link) VALUES(?,?,?,?,?,?,?)",(exam,examiner,day,start,end,cap,d.get("meeting_link"))); db.commit(); sid=cur.lastrowid; db.close(); return jsonify(id=sid,message="Slot created"),201

@portal_bp.route("/slots/<int:slot_id>",methods=["PUT","DELETE"])
@role_required("admin","examiner")
def slot_item(slot_id):
    db=get_db_connection(); slot=db.execute("SELECT s.*,e.booking_start FROM slots s JOIN examinations e ON e.id=s.examination_id WHERE s.id=?",(slot_id,)).fetchone()
    if not slot: db.close(); return jsonify(error="Slot not found"),404
    if session["role"]=="examiner" and slot["examiner_id"]!=session["user_id"]: db.close(); return jsonify(error="Not your slot"),403
    if session["role"]=="examiner" and datetime.now()>=datetime.fromisoformat(slot["booking_start"]): db.close(); return jsonify(error="Slots cannot be changed after booking opens"),403
    if request.method=="DELETE":
        active=db.execute("SELECT COUNT(*) FROM bookings WHERE slot_id=? AND status='Booked'",(slot_id,)).fetchone()[0]
        if active: db.close(); return jsonify(error="Slot has active bookings; reschedule them before removing it"),409
        db.execute("UPDATE slots SET status='Cancelled' WHERE id=?",(slot_id,)); db.commit(); db.close(); return jsonify(message="Slot cancelled")
    d=body();
    try:
        day=d["exam_date"]; start=d["start_time"]; end=d["end_time"]; capacity=int(d["maximum_capacity"])
        if capacity<1 or datetime.fromisoformat(f"{day}T{start}")>=datetime.fromisoformat(f"{day}T{end}"): raise ValueError()
        examiner_id=slot["examiner_id"]
        if session["role"]=="admin" and d.get("examiner_id") not in (None, ""):
            examiner_id=int(d["examiner_id"])
            if not db.execute("SELECT 1 FROM users WHERE id=? AND role='examiner' AND is_active=1",(examiner_id,)).fetchone():
                db.close(); return jsonify(error="Select an active examiner"),400
        if slot["status"] in ("Cancelled", "Completed"):
            db.close(); return jsonify(error="Cancelled or completed slots cannot be edited"),409
        count=db.execute("SELECT COUNT(*) FROM bookings WHERE slot_id=? AND status!='Cancelled'",(slot_id,)).fetchone()[0]
        active=db.execute("SELECT COUNT(*) FROM bookings WHERE slot_id=? AND status='Booked'",(slot_id,)).fetchone()[0]
        if active and (day!=slot["exam_date"] or start!=slot["start_time"] or end!=slot["end_time"] or capacity!=slot["maximum_capacity"]):
            db.close(); return jsonify(error="Reschedule active bookings before changing the slot schedule"),409
        if capacity<count: db.close(); return jsonify(error="Capacity cannot be lower than existing bookings"),409
        status="Full" if capacity==count else "Available"
        if examiner_id!=slot["examiner_id"] and session["role"]=="admin":
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT OR IGNORE INTO examiner_assignments(examination_id,examiner_id) VALUES(?,?)",(slot["examination_id"],examiner_id))
            db.execute("INSERT INTO slot_examiner_changes(slot_id,previous_examiner_id,new_examiner_id,changed_by) VALUES(?,?,?,?)",(slot_id,slot["examiner_id"],examiner_id,session["user_id"]))
        db.execute("UPDATE slots SET examiner_id=?,exam_date=?,start_time=?,end_time=?,maximum_capacity=?,meeting_link=?,status=? WHERE id=?",(examiner_id,day,start,end,capacity,d.get("meeting_link"),status,slot_id)); db.commit(); return jsonify(message="Slot updated and examiner reassigned" if examiner_id!=slot["examiner_id"] else "Slot updated")
    except (KeyError,ValueError,TypeError): db.close(); return jsonify(error="Invalid slot data"),400
    finally: db.close()

@portal_bp.get("/slots/<int:slot_id>/examiner-changes")
@role_required("admin")
def slot_examiner_changes(slot_id):
    db=get_db_connection()
    if not db.execute("SELECT 1 FROM slots WHERE id=?",(slot_id,)).fetchone():
        db.close(); return jsonify(error="Slot not found"),404
    rows=db.execute("""SELECT h.id,h.slot_id,h.changed_at,old.full_name AS previous_examiner,new.full_name AS new_examiner,admin.full_name AS changed_by FROM slot_examiner_changes h JOIN users old ON old.id=h.previous_examiner_id JOIN users new ON new.id=h.new_examiner_id JOIN users admin ON admin.id=h.changed_by WHERE h.slot_id=? ORDER BY h.id""",(slot_id,)).fetchall()
    db.close(); return jsonify(changes=[dict(r) for r in rows])

@portal_bp.route("/bookings",methods=["GET","POST"])
@role_required("admin","examiner","student")
def bookings():
    db=get_db_connection(); role=session["role"]
    if request.method=="GET":
        sql="""SELECT b.*,u.full_name AS student_name,u.email,e.exam_name,s.exam_date,s.start_time,s.end_time,x.full_name AS examiner_name FROM bookings b JOIN users u ON u.id=b.student_id JOIN examinations e ON e.id=b.examination_id JOIN slots s ON s.id=b.slot_id JOIN users x ON x.id=s.examiner_id"""; params=[]
        if role=="student": sql+=" WHERE b.student_id=?"; params=[session["user_id"]]
        elif role=="examiner": sql+=" WHERE s.examiner_id=?"; params=[session["user_id"]]
        rows=db.execute(sql+" ORDER BY s.exam_date DESC,s.start_time",params).fetchall(); db.close(); return jsonify(bookings=[dict(r) for r in rows])
    if role!="student": db.close(); return jsonify(error="Students only"),403
    try: sid=int(body()["slot_id"])
    except (KeyError,ValueError,TypeError): db.close(); return jsonify(error="Valid slot_id required"),400
    try:
        db.execute("BEGIN IMMEDIATE"); slot=db.execute("SELECT s.*,e.booking_start,e.booking_end,e.booking_open,e.status AS exam_status,e.results_published FROM slots s JOIN examinations e ON e.id=s.examination_id WHERE s.id=?",(sid,)).fetchone(); now=datetime.now()
        if not slot or slot["status"]!="Available": db.rollback(); return jsonify(error="Slot is unavailable"),409
        if slot["exam_status"]=="Completed" or slot["results_published"] or not slot["booking_open"] or not datetime.fromisoformat(slot["booking_start"])<=now<=datetime.fromisoformat(slot["booking_end"]): db.rollback(); return jsonify(error="Booking is closed or outside the configured window"),403
        count=db.execute("SELECT COUNT(*) FROM bookings WHERE slot_id=? AND status!='Cancelled'",(sid,)).fetchone()[0]
        if count>=slot["maximum_capacity"]: db.rollback(); return jsonify(error="Slot is full"),409
        cur=db.execute("INSERT INTO bookings(student_id,examination_id,slot_id) VALUES(?,?,?)",(session["user_id"],slot["examination_id"],sid)); db.execute("UPDATE slots SET status=? WHERE id=?",("Full" if count+1>=slot["maximum_capacity"] else "Available",sid)); db.commit(); return jsonify(id=cur.lastrowid,message="Booking confirmed"),201
    except sqlite3.IntegrityError: db.rollback(); return jsonify(error="You already have an active booking for this examination"),409
    finally: db.close()

@portal_bp.post("/bookings/<int:booking_id>/cancel")
@role_required("student")
def cancel_booking(booking_id):
    db=get_db_connection(); row=db.execute("SELECT b.*,e.booking_end FROM bookings b JOIN examinations e ON e.id=b.examination_id WHERE b.id=? AND b.student_id=?",(booking_id,session["user_id"])).fetchone()
    if not row: db.close(); return jsonify(error="Booking not found"),404
    if row["status"]!="Booked": db.close(); return jsonify(error="Only active bookings can be cancelled"),409
    if datetime.now()>datetime.fromisoformat(row["booking_end"]): db.close(); return jsonify(error="Cancellation deadline has passed"),403
    db.execute("UPDATE bookings SET status='Cancelled' WHERE id=?",(booking_id,)); db.execute("UPDATE slots SET status='Available' WHERE id=? AND status='Full'",(row["slot_id"],)); db.commit(); db.close(); return jsonify(message="Booking cancelled")

@portal_bp.get("/dashboard")
@role_required("admin","examiner","student")
def dashboard():
    db=get_db_connection(); role=session["role"]; uid=session["user_id"]; details={}
    if role=="admin":
        out={"total_courses":db.execute("SELECT COUNT(*) FROM courses").fetchone()[0],"total_examinations":db.execute("SELECT COUNT(*) FROM examinations").fetchone()[0],"total_students":db.execute("SELECT COUNT(*) FROM users WHERE role='student'").fetchone()[0],"total_examiners":db.execute("SELECT COUNT(*) FROM users WHERE role='examiner'").fetchone()[0],"total_slots":db.execute("SELECT COUNT(*) FROM slots").fetchone()[0],"total_bookings":db.execute("SELECT COUNT(*) FROM bookings WHERE status!='Cancelled'").fetchone()[0]}
    elif role=="examiner":
        out={"assigned_examinations":db.execute("SELECT COUNT(*) FROM examiner_assignments WHERE examiner_id=?",(uid,)).fetchone()[0],"slots":db.execute("SELECT COUNT(*) FROM slots WHERE examiner_id=?",(uid,)).fetchone()[0],"booked_students":db.execute("SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE s.examiner_id=? AND b.status='Booked'",(uid,)).fetchone()[0],"pending_evaluations":db.execute("SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id LEFT JOIN evaluations v ON v.booking_id=b.id AND v.status='Submitted' WHERE s.examiner_id=? AND b.status='Booked' AND v.id IS NULL",(uid,)).fetchone()[0]}
    else:
        now=datetime.now(); now_text=now.isoformat(sep=" ",timespec="minutes")
        available_exams=db.execute("SELECT e.id,e.exam_name,c.course_name,e.exam_type,e.status FROM examinations e JOIN courses c ON c.id=e.course_id WHERE c.status='active' AND e.status!='Completed' AND e.results_published=0 ORDER BY e.booking_start,e.exam_name").fetchall()
        available_slots=db.execute("""SELECT s.id,s.exam_date,s.start_time,s.end_time,s.maximum_capacity-(SELECT COUNT(*) FROM bookings b WHERE b.slot_id=s.id AND b.status!='Cancelled') AS available_seats,e.exam_name,c.course_name,x.full_name AS examiner_name FROM slots s JOIN examinations e ON e.id=s.examination_id JOIN courses c ON c.id=e.course_id JOIN users x ON x.id=s.examiner_id WHERE s.status='Available' AND e.booking_open=1 AND e.status!='Completed' AND e.results_published=0 AND datetime(e.booking_start)<=datetime(?) AND datetime(e.booking_end)>=datetime(?) AND s.maximum_capacity>(SELECT COUNT(*) FROM bookings b WHERE b.slot_id=s.id AND b.status!='Cancelled') ORDER BY s.exam_date,s.start_time LIMIT 10""",(now_text,now_text)).fetchall()
        booked=db.execute("""SELECT b.id AS booking_id,b.status,s.exam_date,s.start_time,s.end_time,e.exam_name,c.course_name,x.full_name AS examiner_name FROM bookings b JOIN slots s ON s.id=b.slot_id JOIN examinations e ON e.id=b.examination_id JOIN courses c ON c.id=e.course_id JOIN users x ON x.id=s.examiner_id WHERE b.student_id=? AND b.status='Booked' ORDER BY s.exam_date,s.start_time""",(uid,)).fetchall()
        upcoming=[r for r in booked if datetime.fromisoformat(f"{r['exam_date']}T{r['start_time']}")>=now]
        results=db.execute("""SELECT e.exam_name,c.course_name,s.exam_date,s.start_time,v.total_marks,e.maximum_marks,v.remarks FROM evaluations v JOIN bookings b ON b.id=v.booking_id JOIN examinations e ON e.id=b.examination_id JOIN courses c ON c.id=e.course_id JOIN slots s ON s.id=b.slot_id WHERE b.student_id=? AND e.results_published=1 AND v.status='Submitted' ORDER BY s.exam_date DESC""",(uid,)).fetchall()
        out={"active_bookings":len(booked),"available_examinations":len(available_exams),"available_slots":len(available_slots),"upcoming_examinations":len(upcoming),"published_results":len(results)}
        details={"available_examinations":[dict(r) for r in available_exams],"available_slots":[dict(r) for r in available_slots],"booked_slots":[dict(r) for r in booked],"upcoming_examinations":[dict(r) for r in upcoming],"published_results":[dict(r) for r in results]}
    db.close(); return jsonify(statistics=out,details=details)

@portal_bp.get("/admin/reports")
@role_required("admin")
def reports():
    db=get_db_connection()
    rows=db.execute("""SELECT e.id,e.exam_name,c.course_name,e.status,COUNT(DISTINCT s.id) AS total_slots,COUNT(DISTINCT CASE WHEN b.status!='Cancelled' THEN b.id END) AS bookings,COUNT(DISTINCT CASE WHEN v.status='Submitted' THEN v.id END) AS evaluated FROM examinations e JOIN courses c ON c.id=e.course_id LEFT JOIN slots s ON s.examination_id=e.id LEFT JOIN bookings b ON b.slot_id=s.id LEFT JOIN evaluations v ON v.booking_id=b.id GROUP BY e.id ORDER BY e.id DESC""").fetchall()
    db.close(); return jsonify(reports=[dict(r) for r in rows])

@portal_bp.route("/evaluations/<int:booking_id>",methods=["GET","POST"])
@role_required("admin","examiner","student")
def evaluation(booking_id):
    db=get_db_connection(); row=db.execute("SELECT b.*,s.examiner_id,e.id AS exam_id,e.maximum_marks,e.status AS exam_status,e.results_published FROM bookings b JOIN slots s ON s.id=b.slot_id JOIN examinations e ON e.id=b.examination_id WHERE b.id=?",(booking_id,)).fetchone()
    if not row: db.close(); return jsonify(error="Booking not found"),404
    if session["role"]=="examiner" and row["examiner_id"]!=session["user_id"]: db.close(); return jsonify(error="Evaluation is limited to your own slots"),403
    if session["role"]=="student" and (row["student_id"]!=session["user_id"] or not row["results_published"]): db.close(); return jsonify(error="Result is not available"),403
    if request.method=="GET":
        ev=db.execute("SELECT * FROM evaluations WHERE booking_id=? AND status='Submitted'",(booking_id,)).fetchone(); details=[] if not ev else [dict(x) for x in db.execute("SELECT d.*,r.criterion_name,r.maximum_marks FROM evaluation_details d JOIN rubrics r ON r.id=d.rubric_id WHERE d.evaluation_id=?",(ev["id"],)).fetchall()]; db.close(); return jsonify(evaluation=dict(ev) if ev else None,details=details)
    if session["role"]!="examiner": db.close(); return jsonify(error="Examiner access required"),403
    if row["status"]!="Booked": db.close(); return jsonify(error="Only active bookings can be evaluated"),409
    d=body(); marks=d.get("marks",{}); rubrics=db.execute("SELECT * FROM rubrics WHERE examination_id=?",(row["exam_id"],)).fetchall()
    if not rubrics: db.close(); return jsonify(error="This examination has no evaluation rubric"),409
    try:
        total=0; parsed=[]
        for r in rubrics:
            val=float(marks.get(str(r["id"]),marks.get(r["id"],-1)))
            if val<0 or val>r["maximum_marks"]: raise ValueError()
            total+=val; parsed.append((r["id"],val))
        if total>row["maximum_marks"]: raise ValueError()
    except (TypeError,ValueError): db.close(); return jsonify(error="Each criterion mark must be within its maximum and total within exam maximum"),400
    ev=db.execute("SELECT id,status FROM evaluations WHERE booking_id=?",(booking_id,)).fetchone()
    if ev and ev["status"]=="Submitted": db.close(); return jsonify(error="Submitted evaluation is locked to preserve the assessment record"),409
    if ev: eid=ev["id"]; db.execute("DELETE FROM evaluation_details WHERE evaluation_id=?",(eid,)); db.execute("UPDATE evaluations SET total_marks=?,remarks=?,status='Submitted',evaluation_date=CURRENT_TIMESTAMP WHERE id=?",(total,d.get("remarks",""),eid))
    else: cur=db.execute("INSERT INTO evaluations(booking_id,student_id,examiner_id,total_marks,remarks,status,evaluation_date) VALUES(?,?,?,?,?,'Submitted',CURRENT_TIMESTAMP)",(booking_id,row["student_id"],session["user_id"],total,d.get("remarks",""))); eid=cur.lastrowid
    db.executemany("INSERT INTO evaluation_details(evaluation_id,rubric_id,marks_obtained) VALUES(?,?,?)",[(eid,r,m) for r,m in parsed]); db.execute("UPDATE bookings SET status='Completed' WHERE id=?",(booking_id,)); db.commit(); db.close(); return jsonify(message="Evaluation submitted",total_marks=total)

@portal_bp.post("/examinations/<int:exam_id>/publish")
@role_required("admin")
def publish(exam_id):
    db=get_db_connection(); exam=db.execute("SELECT status FROM examinations WHERE id=?",(exam_id,)).fetchone()
    if not exam: db.close(); return jsonify(error="Examination not found"),404
    if exam["status"]!="Completed": db.close(); return jsonify(error="Examiner must mark the examination complete before publication"),409
    pending=db.execute("SELECT COUNT(*) FROM bookings WHERE examination_id=? AND status='Booked'",(exam_id,)).fetchone()[0]
    if pending: db.close(); return jsonify(error="Active bookings must be evaluated or cancelled before publication"),409
    db.execute("UPDATE examinations SET results_published=1 WHERE id=?",(exam_id,)); db.commit(); db.close(); return jsonify(message="Results published"),200

@portal_bp.post("/examinations/<int:exam_id>/complete")
@role_required("examiner")
def complete_exam(exam_id):
    db=get_db_connection()
    if not db.execute("SELECT 1 FROM examinations WHERE id=?",(exam_id,)).fetchone(): db.close(); return jsonify(error="Examination not found"),404
    if not db.execute("SELECT 1 FROM examiner_assignments WHERE examination_id=? AND examiner_id=?",(exam_id,session["user_id"])).fetchone(): db.close(); return jsonify(error="You are not assigned to this examination"),403
    pending=db.execute("SELECT COUNT(*) FROM bookings WHERE examination_id=? AND status='Booked'",(exam_id,)).fetchone()[0]
    if pending: db.close(); return jsonify(error="Evaluate or cancel all active bookings before completing the examination"),409
    cur=db.execute("UPDATE examinations SET status='Completed' WHERE id=?",(exam_id,))
    if cur.rowcount:
        db.execute("UPDATE slots SET status='Completed' WHERE examination_id=? AND status IN ('Available','Full')",(exam_id,))
    db.commit(); db.close(); return (jsonify(message="Examination marked complete"),200) if cur.rowcount else (jsonify(error="Examination not found"),404)

@portal_bp.put("/bookings/<int:booking_id>/reschedule")
@role_required("admin")
def reschedule(booking_id):
    sid=body().get("slot_id"); db=get_db_connection()
    try:
        db.execute("BEGIN IMMEDIATE"); b=db.execute("SELECT * FROM bookings WHERE id=?",(booking_id,)).fetchone(); s=db.execute("SELECT * FROM slots WHERE id=? AND status IN ('Available','Full')",(sid,)).fetchone()
        if not b or not s: db.rollback(); return jsonify(error="Booking or slot not found"),404
        if b["status"]!="Booked": db.rollback(); return jsonify(error="Only active bookings can be rescheduled"),409
        if b["examination_id"]!=s["examination_id"]: db.rollback(); return jsonify(error="Slot must belong to the same examination"),400
        used=db.execute("SELECT COUNT(*) FROM bookings WHERE slot_id=? AND status!='Cancelled' AND id!=?",(sid,booking_id)).fetchone()[0]
        if used>=s["maximum_capacity"]: db.rollback(); return jsonify(error="Destination slot is full"),409
        old=b["slot_id"]; db.execute("INSERT INTO booking_changes(booking_id,previous_slot_id,new_slot_id,changed_by) VALUES(?,?,?,?)",(booking_id,old,sid,session["user_id"])); db.execute("UPDATE bookings SET slot_id=? WHERE id=?",(sid,booking_id)); db.execute("UPDATE slots SET status=CASE WHEN ? >= maximum_capacity THEN 'Full' ELSE 'Available' END WHERE id=?",(used+1,sid)); db.execute("UPDATE slots SET status=CASE WHEN (SELECT COUNT(*) FROM bookings WHERE slot_id=? AND status!='Cancelled')>=maximum_capacity THEN 'Full' ELSE 'Available' END WHERE id=?",(old,old)); db.commit(); return jsonify(message="Booking rescheduled")
    finally: db.close()

@portal_bp.get("/bookings/<int:booking_id>/changes")
@role_required("admin","examiner","student")
def booking_changes(booking_id):
    db=get_db_connection(); booking=db.execute("SELECT b.student_id,b.slot_id,s.examiner_id FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.id=?",(booking_id,)).fetchone()
    if not booking: db.close(); return jsonify(error="Booking not found"),404
    role=session["role"]
    if role=="student" and booking["student_id"]!=session["user_id"]: db.close(); return jsonify(error="Access denied"),403
    if role=="examiner" and booking["examiner_id"]!=session["user_id"]: db.close(); return jsonify(error="Access denied"),403
    rows=db.execute("""SELECT h.id,h.changed_at,p.exam_date AS previous_date,p.start_time AS previous_start,n.exam_date AS new_date,n.start_time AS new_start,u.full_name AS changed_by FROM booking_changes h JOIN slots p ON p.id=h.previous_slot_id JOIN slots n ON n.id=h.new_slot_id JOIN users u ON u.id=h.changed_by WHERE h.booking_id=? ORDER BY h.id""",(booking_id,)).fetchall(); db.close(); return jsonify(changes=[dict(r) for r in rows])
