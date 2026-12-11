import csv
import html
import os
import smtplib
from email.message import EmailMessage
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from celery_app import celery
from config import DATABASE_PATH
import sqlite3

EXPORT_DIR=Path(__file__).resolve().parent.parent.parent/"exports"
EXPORT_DIR.mkdir(exist_ok=True)

def connect():
    db=sqlite3.connect(DATABASE_PATH); db.row_factory=sqlite3.Row; return db

def send_email(recipient, subject, content, subtype="plain"):
    host=os.getenv("EMP_SMTP_HOST"); username=os.getenv("EMP_SMTP_USERNAME"); password=os.getenv("EMP_SMTP_PASSWORD")
    sender=os.getenv("EMP_SMTP_FROM",username or "")
    if not all((host,recipient,sender)):
        return False
    message=EmailMessage(); message["Subject"]=subject; message["From"]=sender; message["To"]=recipient
    message.set_content(content,subtype=subtype)
    try:
        port=int(os.getenv("EMP_SMTP_PORT","587"))
        if port==465:
            with smtplib.SMTP_SSL(host,port,timeout=15) as smtp:
                if username and password: smtp.login(username,password)
                smtp.send_message(message)
        else:
            with smtplib.SMTP(host,port,timeout=15) as smtp:
                smtp.starttls()
                if username and password: smtp.login(username,password)
                smtp.send_message(message)
        return True
    except Exception as exc:
        print(f"Email delivery failed for {recipient}: {exc}")
        return False

@celery.task(name="jobs.tasks.daily_reminders")
def daily_reminders():
    day=datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat(); db=connect(); rows=db.execute("""SELECT u.email,u.full_name,e.exam_name,s.exam_date,s.start_time,e.instructions,x.full_name examiner FROM bookings b JOIN users u ON u.id=b.student_id JOIN slots s ON s.id=b.slot_id JOIN examinations e ON e.id=b.examination_id JOIN users x ON x.id=s.examiner_id WHERE b.status='Booked' AND s.exam_date=?""",(day,)).fetchall(); db.close()
    prepared=[dict(r) for r in rows]
    hook=os.getenv("EMP_CHAT_WEBHOOK")
    if hook:
        import urllib.request, json
        for item in prepared:
            payload=json.dumps({"text":f"Reminder for {item['full_name']}: {item['exam_name']} on {item['exam_date']} at {item['start_time']} with {item['examiner']}. {item['instructions'] or ''}"}).encode()
            req=urllib.request.Request(hook,data=payload,headers={"Content-Type":"application/json"})
            try: urllib.request.urlopen(req,timeout=8).read()
            except Exception as exc: print(f"Reminder delivery failed for {item['email']}: {exc}")
    else:
        delivered=0
        for item in prepared:
            message=f"Hello {item['full_name']},\n\nReminder: {item['exam_name']} is scheduled for {item['exam_date']} at {item['start_time']}. Examiner: {item['examiner']}.\n\nInstructions: {item['instructions'] or 'None provided'}"
            delivered+=bool(send_email(item["email"],f"Examination reminder: {item['exam_name']}",message))
        if not os.getenv("EMP_SMTP_HOST"):
            print(f"Reminder notifications prepared for {len(prepared)} student(s); no webhook/email configured, nothing was delivered.")
        else:
            print(f"Reminder email delivery completed for {delivered} of {len(prepared)} student(s).")
    return {"prepared":len(prepared)}

@celery.task(name="jobs.tasks.monthly_report")
def monthly_report():
    today=datetime.now(ZoneInfo("Asia/Kolkata")).date(); end=today.replace(day=1); start=(end-timedelta(days=1)).replace(day=1); db=connect()
    conducted=db.execute("SELECT COUNT(DISTINCT e.id) FROM examinations e JOIN slots s ON s.examination_id=e.id WHERE e.status='Completed' AND date(s.exam_date)>=date(?) AND date(s.exam_date)<date(?)",(start.isoformat(),end.isoformat())).fetchone()[0]
    evaluated=db.execute("SELECT COUNT(DISTINCT student_id) FROM evaluations WHERE status='Submitted' AND date(evaluation_date)>=date(?) AND date(evaluation_date)<date(?)",(start.isoformat(),end.isoformat())).fetchone()[0]
    completed=db.execute("SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.status='Completed' AND date(s.exam_date)>=date(?) AND date(s.exam_date)<date(?)",(start.isoformat(),end.isoformat())).fetchone()[0]
    pending=db.execute("SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.status='Booked' AND date(s.exam_date)>=date(?) AND date(s.exam_date)<date(?)",(start.isoformat(),end.isoformat())).fetchone()[0]
    active=db.execute("SELECT u.full_name,COUNT(v.id) total FROM users u JOIN evaluations v ON v.examiner_id=u.id WHERE u.role='examiner' AND date(v.evaluation_date)>=date(?) AND date(v.evaluation_date)<date(?) GROUP BY u.id ORDER BY total DESC LIMIT 5",(start.isoformat(),end.isoformat())).fetchall(); db.close()
    rows="".join(f"<tr><td>{html.escape(r['full_name'])}</td><td>{r['total']}</td></tr>" for r in active)
    report=f"<!doctype html><h1>EMP Monthly Examination Report</h1><p>Period: {start} to {end}</p><ul><li>Examinations conducted: {conducted}</li><li>Students evaluated: {evaluated}</li><li>Completed bookings: {completed}</li><li>Pending evaluations: {pending}</li></ul><h2>Most active examiners</h2><table><tr><th>Examiner</th><th>Evaluations</th></tr>{rows}</table>"
    EXPORT_DIR.mkdir(exist_ok=True); path=EXPORT_DIR/f"monthly-report-{start:%Y-%m}.html"; path.write_text(report,encoding="utf-8")
    admin_email=os.getenv("EMP_REPORT_EMAIL",os.getenv("EMP_ADMIN_EMAIL","admin@emp.com"))
    if os.getenv("EMP_SMTP_HOST"):
        delivered=send_email(admin_email,f"EMP monthly report: {start:%B %Y}",report,"html")
        if delivered: print(f"Monthly report email sent to {admin_email}; local copy saved to {path}.")
        else: print(f"Monthly report saved to {path}; email delivery failed.")
    else: print(f"Monthly report saved to {path}; no SMTP credentials configured, nothing was emailed.")
    return str(path)

@celery.task(name="jobs.tasks.export_history")
def export_history(student_id):
    db=connect(); rows=db.execute("""SELECT b.student_id,e.exam_name,c.course_name,s.exam_date,x.full_name examiner,v.total_marks,b.status FROM bookings b JOIN examinations e ON e.id=b.examination_id JOIN courses c ON c.id=e.course_id JOIN slots s ON s.id=b.slot_id LEFT JOIN evaluations v ON v.booking_id=b.id JOIN users x ON x.id=COALESCE(v.examiner_id,s.examiner_id) WHERE b.student_id=? ORDER BY s.exam_date DESC""",(student_id,)).fetchall(); db.close()
    EXPORT_DIR.mkdir(exist_ok=True); path=EXPORT_DIR/f"history-{student_id}-{datetime.now():%Y%m%d%H%M%S}.csv"
    with path.open("w",newline="",encoding="utf-8-sig") as file:
        writer=csv.writer(file); writer.writerow(["Student ID","Examination Name","Course","Examination Date","Examiner","Marks Obtained","Booking Status"]); writer.writerows([tuple(r) for r in rows])
    return str(path)
