"""
Django settings for FlyCompare project.

Supports PostgreSQL as the primary database (with DB_ENGINE=postgresql) and
an automatic or explicit SQLite fallback (DB_ENGINE=sqlite) for local demos.
"""

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

BASE_DIR = Path(__file__).resolve().parent.parent

if load_dotenv is not None:
    load_dotenv(BASE_DIR / ".env", override=True)

SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "django-insecure-flycompare-dev-key-change-in-production",
)

DEBUG = os.environ.get("DJANGO_DEBUG", "True").lower() in ("1", "true", "yes")

ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if h.strip()
]

RENDER_EXTERNAL_HOSTNAME = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
if RENDER_EXTERNAL_HOSTNAME and RENDER_EXTERNAL_HOSTNAME not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)

CSRF_TRUSTED_ORIGINS = [
    f"https://{h}" for h in ALLOWED_HOSTS if h not in ("127.0.0.1", "localhost", "*")
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
    "accounts",
    "flights",
    "tracking",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "flycompare.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "flycompare.wsgi.application"
ASGI_APPLICATION = "flycompare.asgi.application"

# Database configuration: PostgreSQL primary, SQLite fallback
DB_ENGINE = os.environ.get("DB_ENGINE", "sqlite").strip().lower()

if DB_ENGINE in ("postgres", "postgresql"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("DB_NAME", "flycompare_db"),
            "USER": os.environ.get("DB_USER", "postgres"),
            "PASSWORD": os.environ.get("DB_PASSWORD", "postgres"),
            "HOST": os.environ.get("DB_HOST", "localhost"),
            "PORT": os.environ.get("DB_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"

# External API Configuration
FLIGHT_API_MODE = os.environ.get("FLIGHT_API_MODE", "live").strip().lower()
TRACKING_API_MODE = os.environ.get("TRACKING_API_MODE", "live").strip().lower()
EXTERNAL_API_TIMEOUT = int(os.environ.get("EXTERNAL_API_TIMEOUT", "15"))

# Authorised Flight Search & Price Comparison APIs
OCTOTRIP_MCP_URL = os.environ.get(
    "OCTOTRIP_MCP_URL", "https://mcp.octotrip.app/flights/mcp"
)
OCTOTRIP_ENABLED = os.environ.get("OCTOTRIP_ENABLED", "False").lower() in (
    "1",
    "true",
    "yes",
)

IGNAV_API_BASE_URL = os.environ.get("IGNAV_API_BASE_URL", "https://ignav.com").rstrip("/")
IGNAV_API_KEY = os.environ.get("IGNAV_API_KEY", "").strip()

KTEMIA_API_BASE_URL = os.environ.get("KTEMIA_API_BASE_URL", "https://api.ktemia.com").rstrip("/")
KTEMIA_API_KEY = os.environ.get("KTEMIA_API_KEY", "").strip()

DUFFEL_API_TOKEN = os.environ.get("DUFFEL_API_TOKEN", "").strip()
SERPAPI_API_KEY = os.environ.get("SERPAPI_API_KEY", "").strip()
FLASK_FLIGHT_API_URL = os.environ.get("FLASK_FLIGHT_API_URL", "").strip().rstrip("/")

AVIATIONSTACK_BASE_URL = os.environ.get(
    "AVIATIONSTACK_BASE_URL", "http://api.aviationstack.com/v1"
).rstrip("/")
AVIATIONSTACK_API_KEY = os.environ.get("AVIATIONSTACK_API_KEY", "").strip()

OPENSKY_BASE_URL = os.environ.get(
    "OPENSKY_BASE_URL", "https://opensky-network.org/api"
).rstrip("/")
OPENSKY_USERNAME = os.environ.get("OPENSKY_USERNAME", "").strip()
OPENSKY_PASSWORD = os.environ.get("OPENSKY_PASSWORD", "").strip()

PNR_API_BASE_URL = os.environ.get("PNR_API_BASE_URL", "").strip().rstrip("/")
PNR_API_KEY = os.environ.get("PNR_API_KEY", "").strip()

# Power BI Live Feed Token (for Power BI Desktop -> Get Data -> From Web)
POWERBI_API_TOKEN = os.environ.get("POWERBI_API_TOKEN", "flycompare-powerbi-2027").strip()

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "flycompare": {
            "format": "[%(asctime)s] %(levelname)s %(name)s: %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "flycompare",
        },
    },
    "loggers": {
        "flights": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "tracking": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
    },
}
