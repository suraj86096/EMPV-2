from celery import Celery
from celery.schedules import crontab
from config import REDIS_URL

celery = Celery("emp", broker=REDIS_URL, backend=REDIS_URL, include=["jobs.tasks"])
celery.conf.update(timezone="Asia/Kolkata", enable_utc=True, beat_schedule={
    "daily-exam-reminders": {"task":"jobs.tasks.daily_reminders","schedule":crontab(hour=8, minute=0)},
    "monthly-exam-report": {"task":"jobs.tasks.monthly_report","schedule":crontab(day_of_month=1,hour=1,minute=0)},
})

# Import tasks so task registration is visible immediately to the CLI and status endpoints.
import jobs.tasks
