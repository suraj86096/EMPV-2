
from pathlib import Path
import os
import secrets

BASE_DIR = Path(__file__).resolve().parent

DATABASE_PATH = Path(os.environ.get("EMP_DATABASE_PATH", BASE_DIR / "emp.db"))

SECRET_KEY = os.environ.get("EMP_SECRET_KEY") or secrets.token_hex(32)
ADMIN_EMAIL = os.environ.get("EMP_ADMIN_EMAIL", "admin@emp.com")
ADMIN_PASSWORD = os.environ.get("EMP_ADMIN_PASSWORD", "Admin@123")
REDIS_URL = os.environ.get("EMP_REDIS_URL", "redis://localhost:6379/0")
