# Examination Management Portal (EMP-V2)

> **Before submission:** replace the student and video placeholders, add the required screenshots, and keep the final report within five pages after exporting it to PDF.

## Student and project details

- Student name: **[Add name]**
- Student ID / roll number: **[Add ID]**
- Course / batch: **[Add course and batch]**
- Project: **Examination Management Portal (EMP-V2)**
- Presentation video (Drive link, access enabled for anyone with the link): **[Add link]**

## Problem and approach

Institutions that coordinate exams through spreadsheets and messages can struggle to track examiner availability, prevent booking conflicts, apply consistent evaluation criteria and release results. EMP-V2 centralizes these workflows for administrators, examiners and students.

The application uses a Flask JSON API, a Vue single-page interface styled with Bootstrap, and a programmatically initialized SQLite database. Signed Flask sessions identify the logged-in user and role. Database constraints and transactions enforce single active bookings and slot capacity. Redis caches common reads, and Celery runs scheduled notifications/reports and student-triggered CSV exports.

## Roles and implemented workflows

- **Admin:** manages courses, examinations, rubrics, examiner accounts and assignments; controls slot and booking windows; views users, slots, bookings and reports; reschedules bookings; publishes results.
- **Examiner:** views assigned examinations, creates slots during the configured period, sees booked students, submits rubric marks and feedback, and marks examinations complete.
- **Student:** registers, updates a profile, searches portal records, books and cancels slots within the booking window, views history and published results, and requests an asynchronous CSV export.

The API rejects duplicate active bookings, over-capacity bookings, invalid period actions and evaluations by examiners who do not own the booking. Results are visible to students after Admin publication.

## Frameworks and libraries

Flask, Vue 3 (global browser build), Bootstrap 5, SQLite (`sqlite3`), Redis, Celery, Werkzeug password hashing and Python standard-library modules. The database schema and default Admin are created by application code. No ORM or additional CSS framework is used.

## Database design

```mermaid
erDiagram
    USERS ||--o{ COURSES : creates
    COURSES ||--o{ EXAMINATIONS : contains
    USERS ||--o{ EXAMINER_ASSIGNMENTS : examiner
    EXAMINATIONS ||--o{ EXAMINER_ASSIGNMENTS : assigns
    EXAMINATIONS ||--o{ RUBRICS : defines
    EXAMINATIONS ||--o{ SLOTS : schedules
    USERS ||--o{ SLOTS : creates
    USERS ||--o{ BOOKINGS : makes
    EXAMINATIONS ||--o{ BOOKINGS : records
    SLOTS ||--o{ BOOKINGS : receives
    BOOKINGS ||--o| EVALUATIONS : evaluated_as
    USERS ||--o{ EVALUATIONS : examines
    EVALUATIONS ||--o{ EVALUATION_DETAILS : itemizes
    RUBRICS ||--o{ EVALUATION_DETAILS : scores
    BOOKINGS ||--o{ BOOKING_CHANGES : rescheduled
    SLOTS ||--o{ BOOKING_CHANGES : previous_slot
    SLOTS ||--o{ BOOKING_CHANGES : new_slot
    USERS ||--o{ BOOKING_CHANGES : changed_by
```

The tables are `users`, `courses`, `examinations`, `examiner_assignments`, `rubrics`, `slots`, `bookings`, `booking_changes`, `evaluations` and `evaluation_details`. Foreign keys represent ownership and history. A partial unique index allows at most one non-cancelled booking per student and examination. Slot booking uses an immediate SQLite transaction and checks capacity before inserting.

## API resources

All endpoints are under `/api`; `{id}` parameters are integer IDs unless noted.

| Resource | Methods and routes | Access |
|---|---|---|
| Authentication | `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `PUT /auth/profile`, `POST /auth/logout`, `POST /auth/create-examiner` | Student registration; role guarded otherwise |
| Admin dashboard | `GET /admin/dashboard`, `GET /dashboard`, `GET /admin/reports` | Admin for admin resources; role-aware dashboard |
| Courses | `GET, POST /admin/courses`; `GET, PUT, DELETE /admin/courses/{id}`; `GET /courses` | Admin writes; authenticated reads |
| Examinations | `GET, POST /admin/examinations`; `GET, PUT, DELETE /admin/examinations/{id}`; `GET /examinations`; `PUT /examinations/{id}/windows`; `POST /examinations/{id}/complete`; `POST /examinations/{id}/publish` | Role guarded by workflow |
| Rubrics | `GET, POST /rubrics/{exam_id}`; `PUT, DELETE /rubrics/item/{rubric_id}` | Admin manages; authorized roles read |
| Users and assignments | `GET /users`; `POST /examiners`; `PUT, DELETE /users/{id}`; `GET /assignments`; `GET, POST /examinations/{id}/examiners`; `DELETE /examinations/{id}/examiners/{examiner_id}` | Admin |
| Slots | `GET, POST /slots`; `PUT, DELETE /slots/{id}` | Role and exam window guarded |
| Bookings | `GET, POST /bookings`; `POST /bookings/{id}/cancel`; `PUT /bookings/{id}/reschedule`; `GET /bookings/{id}/changes` | Role and ownership guarded |
| Evaluation | `GET, POST /evaluations/{booking_id}` | Assigned examiner evaluates; student reads after publication |
| CSV export | `POST /exports`; `GET /exports/{task_id}`; `GET /exports/{task_id}/download` | Student; export ownership checked |
| Cache and health | `GET /cache-status`; `GET /health` | Admin for cache status; public health check |

## Background jobs and caching

Redis stores cached examination, rubric and schedule reads with expiry; API mutations invalidate relevant cache keys. The portal falls back to SQLite when Redis is unavailable. Celery Beat schedules student reminders daily at 08:00 Asia/Kolkata and the monthly HTML report on day one at 01:00 Asia/Kolkata. Reminders use a configured Google Chat webhook or SMTP email. Students can enqueue a CSV history export from the dashboard; task status is polled before download. SMTP and webhook delivery require local credentials and are not assumed to have succeeded without them.

## AI / LLM declaration

An AI coding assistant was used to review the project against the supplied requirements, help refactor the Vue interface into smaller components, and edit project documentation/configuration. The student must review and understand all submitted code and should amend this declaration if other AI tools or assistance were used.

## Demonstration evidence and remaining submission fields

- Login screenshot: **[Add screenshot]**
- Admin dashboard screenshot: **[Add screenshot]**
- Student booking/results screenshot: **[Add screenshot]**
- Examiner evaluation screenshot: **[Add screenshot]**
- Presentation video: **[Add Drive link and verify link access]**
- Student name, ID and course details above must be completed by the submitter.

Local validation completed: backend Python compilation, frontend JavaScript syntax checks, and dependency consistency (`pip check`) passed. The monthly HTML report was generated, sent to the configured Admin email, and also processed successfully as a queued Celery task. A student-triggered CSV export completed and downloaded; the verified file contained the required header columns but no data rows because that student had no bookings. Redis returned cache hits for examination, rubric and schedule reads. Celery Beat and Worker started successfully; the first natural monthly schedule firing and daily reminder delivery remain to be demonstrated. Capture fresh screenshots, add the student's submission details and video link above, and recheck the full demo after extracting the final ZIP on the presentation machine.
