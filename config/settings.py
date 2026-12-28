import os, secrets
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent
EN_LIGNE = "RAILWAY_ENVIRONMENT_NAME" in os.environ
if EN_LIGNE:
    SECRET_KEY = os.environ["SECRET_KEY"]
else:
    key = BASE_DIR / "secret.key"
    if not key.exists():
        key.write_text(secrets.token_urlsafe(50))
    SECRET_KEY = key.read_text()
DEBUG = not EN_LIGNE
domaine = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "")
ALLOWED_HOSTS = ["127.0.0.1", "localhost"] + ([domaine] if domaine else [])
CSRF_TRUSTED_ORIGINS = [f"https://{domaine}"] if domaine else []

ALLOWED_HOSTS.append("quin-star.up.railway.app")
CSRF_TRUSTED_ORIGINS.append("https://quin-star.up.railway.app")

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = EN_LIGNE
INSTALLED_APPS = ["django.contrib." + a for a in ("auth", "contenttypes", "sessions", "messages", "staticfiles")] + ["core"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages"]}}]
fichier = BASE_DIR / "motdepasse_postgres.txt"
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": os.environ.get("PGDATABASE", "quincaillerie"),
    "USER": os.environ.get("PGUSER", "postgres"),
    "PASSWORD": os.environ.get("PGPASSWORD") or (fichier.read_text(encoding="utf-8-sig").strip() if fichier.exists() else ""),
    "HOST": os.environ.get("PGHOST", "localhost"),
    "PORT": os.environ.get("PGPORT", "5433")}}
AUTH_USER_MODEL = "core.User"
AUTH_PASSWORD_VALIDATORS = [{"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"}]
LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Africa/Lubumbashi"
USE_TZ = True
STATIC_URL = "static/"
MEDIA_URL = "/media/"
MEDIA_ROOT = os.environ.get("RAILWAY_VOLUME_MOUNT_PATH") or BASE_DIR / "media"
LOGIN_URL = "connexion"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
