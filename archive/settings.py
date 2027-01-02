import os
import secrets
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
STATE = Path(os.getenv("STATE_DIR", BASE / "state")).resolve()
os.umask(0o077)
FILES = STATE / "objects"
FILES.mkdir(parents=True, exist_ok=True)
key = STATE / "secret"
if not key.exists():
    if (STATE / "archive.sqlite3").exists():
        raise RuntimeError("缺少密钥，请从备份还原 secret")
    with key.open("x") as f:
        f.write(secrets.token_urlsafe(64))
SECRET_KEY = key.read_text().strip()
if len(SECRET_KEY) < 50:
    raise RuntimeError("密钥无效")

DOMAIN = os.getenv("ARCHIVE_HOST", "").strip().lower()
ALLOWED_HOSTS = [DOMAIN] if DOMAIN else ["127.0.0.1", "localhost", "testserver"]
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = bool(DOMAIN)
if DOMAIN:
    CSRF_TRUSTED_ORIGINS = ["https://" + DOMAIN]
SESSION_COOKIE_NAME = "zd_session"
CSRF_COOKIE_NAME = "zd_csrf"
SESSION_COOKIE_AGE = 12 * 3600
REMEMBER_SESSION_AGE = 30 * 24 * 3600
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = "Strict"
INSTALLED_APPS = ["django.contrib.sessions", "archive"]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": STATE / "archive.sqlite3",
        "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"},
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
TIME_ZONE = "Asia/Shanghai"
USE_TZ = True
ROOT_URLCONF = "archive.urls"
MIDDLEWARE = [
    "archive.middleware.Guard",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
]
CSRF_FAILURE_VIEW = "archive.middleware.csrf_failure"
DATA_UPLOAD_MAX_MEMORY_SIZE = 16 * 1024 * 1024
SECURE_REFERRER_POLICY = "same-origin"
