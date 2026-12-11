# Examination Management Portal (EMP-V2)

A local demonstration portal for Admin, Examiner and Student examination workflows.

## Stack and features

- Flask APIs with signed sessions and Werkzeug password hashing.
- Vue 3 and Bootstrap 5 frontend served locally for offline demos.
- SQLite schema is created programmatically on startup, and the default Admin is inserted if one does not exist.
- Redis cache for examination lists, rubrics and schedules. When Redis is unavailable, the app reports that state and serves data from SQLite.
- Celery with Redis broker/backend for daily reminders, monthly reports and asynchronous student CSV exports.
- Admin course and examination CRUD, examiner account creation, rubric/slot/booking management and result publication.
- Student registration, slot booking/cancellation, history and export.
- Examiner slot creation and rubric based evaluation.

## Folder structure

```text
backend/
  app.py, config.py, database.py, cache.py, celery_app.py
  routes/ (auth.py, admin.py, portal.py)
  jobs/ (tasks.py)
frontend/
  index.html, css/app.css, js/app.js, js/components.js, vendor/
requirements.txt
README.md
REPORT.md
```

## Setup (PowerShell)

```powershell
cd C:\Users\Suraj\EMP-V-2
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Python 3.10+ is recommended. The SQLite database is created at `backend/emp.db` at startup. Keep `EMP_DATABASE_PATH` unset for the normal local database.

## Local demo account

- Email: `admin@emp.com`
- Password: `Admin@123`

The account is inserted only when no Admin exists. Set `EMP_ADMIN_EMAIL`, `EMP_ADMIN_PASSWORD` and `EMP_SECRET_KEY` before the first startup to choose local credentials. Change the development password for any shared deployment.

## Start services

Redis must be running at `localhost:6379` (or set `EMP_REDIS_URL`). With Docker installed, start a local instance:

```powershell
docker run --name emp-redis -p 6379:6379 -d redis:7-alpine
```

If the `emp-redis` container already exists, start it with `docker start emp-redis` instead of creating it again. Start Docker Desktop first.

In separate PowerShell terminals from the project directory:

```powershell
.\.venv\Scripts\Activate.ps1
$env:EMP_SECRET_KEY = "replace-with-a-local-random-secret"
python backend\app.py
```

```powershell
.\.venv\Scripts\Activate.ps1
Set-Location backend
# Set EMP_SMTP_* and EMP_REPORT_EMAIL in this terminal if jobs should send email.
celery -A celery_app.celery worker --loglevel=INFO --pool=solo
```

```powershell
.\.venv\Scripts\Activate.ps1
Set-Location backend
celery -A celery_app.celery beat --loglevel=INFO
```

The Flask app is at http://127.0.0.1:5000. Vue and Bootstrap are bundled under `frontend/vendor/`, so the interface works offline. If Redis is down, the portal remains usable with SQLite; cache status reports the fallback. Celery tasks require Redis and a running worker. Set `EMP_CHAT_WEBHOOK` for Google Chat reminder delivery, or configure `EMP_SMTP_HOST`, `EMP_SMTP_PORT`, `EMP_SMTP_USERNAME`, `EMP_SMTP_PASSWORD` and optionally `EMP_SMTP_FROM` for email. `EMP_REPORT_EMAIL` can override the report recipient. Without notification settings, reminders are logged as prepared only and monthly HTML reports are saved under `exports/`.

## Demo flow

1. Sign in as the Admin and add a course.
2. Add an examiner, create an examination with valid sequential slot and booking windows, and assign the examiner.
3. Add rubric criteria and create an initial slot as Admin. Examiners can add their own slots while their slot-creation window is open.
4. Register a Student in another browser session, then book the available slot.
5. Sign in as the examiner, open Bookings, submit rubric marks and remarks, then open Examinations and mark the exam complete.
6. Sign in as Admin and publish the examination results. The Student can then view results and request a CSV history export.

Evaluation API: `POST /api/evaluations/<booking_id>` with JSON like `{"marks":{"1":8},"remarks":"Good work"}`. Marks are bounded by each rubric and the examination maximum. Examiner completion: `POST /api/examinations/<exam_id>/complete`. Admin publication: `POST /api/examinations/<exam_id>/publish`.

## Useful API endpoints

- Auth: `/api/auth/register`, `/api/auth/login`, `/api/auth/me`, `/api/auth/logout`
- Admin courses/examinations/dashboard: `/api/admin/courses`, `/api/admin/examinations`, `/api/admin/dashboard`
- Portal: `/api/examinations`, `/api/rubrics/<exam_id>`, `/api/slots`, `/api/bookings`, `/api/dashboard`
- Export: `POST /api/exports`, poll `GET /api/exports/<task_id>`, download when ready.

## Validation notes

Local checks completed: Python backend compilation, JavaScript syntax checks, and `pip check`. During the local demo, the monthly HTML report was generated and emailed; a Celery queued report task completed successfully; the student CSV export completed; and Redis cache hits were confirmed for examinations, rubrics and schedules. The export tested so far had only the required header row because that student had no booking history. The monthly task was manually enqueued for the worker test; the first natural Beat run is still pending its scheduled date. Daily reminder delivery has not been verified. See `REPORT.md` for evidence and remaining submission items.

## Submission checklist

- Fill in student name, ID and course in `REPORT.md`.
- Add the required screenshots and a Drive video link with access enabled for anyone with the link.
- Review the AI/LLM declaration and make sure you can explain the submitted code.
- The report must remain within five pages when exported to PDF.
- Create the single ZIP from the project source; exclude `.venv`, `backend/emp.db`, generated exports and Python cache folders.
- Also exclude `backend/celerybeat-schedule.*` and any previous submission ZIP from the archive.
