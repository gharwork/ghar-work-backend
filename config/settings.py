# config/settings.py

import json
from pathlib import Path
from datetime import timedelta
from decouple import config
from corsheaders.defaults import default_headers

# BASE

BASE_DIR = Path(__file__).resolve().parent.parent


# ENVIRONMENT

ENVIRONMENT = config(
    "ENVIRONMENT",
    default="production" if config("VERCEL_GIT_COMMIT_REF", default="") == "main" else "development",
).lower()


if ENVIRONMENT not in {
    "development",
    "production",
}:
    raise ValueError("ENVIRONMENT must be either " "'development' or 'production'.")

# SECURITY

DJANGO_SECRET_KEY = config("DJANGO_SECRET_KEY", default=None)
if not DJANGO_SECRET_KEY:
    raise ValueError("DJANGO_SECRET_KEY environment variable is missing. It is required for startup.")
if len(DJANGO_SECRET_KEY) < 50:
    raise ValueError(
        f"DJANGO_SECRET_KEY is too short ({len(DJANGO_SECRET_KEY)} characters). It must be at least 50 characters long."
    )

SECRET_KEY = DJANGO_SECRET_KEY


# DEBUG
DEBUG = config("DEBUG", default=False, cast=bool)

# CORS
CORS_ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5500",
    "https://gharwork.vercel.app",
    "https://gharwork-dev.vercel.app",
]

# ALLOWED HOSTS
ALLOWED_HOSTS = [
    host.strip()
    for host in config(
        "ALLOWED_HOSTS",
        default="127.0.0.1,localhost,ghar-work-backend-develop.vercel.app,ghar-work-backend.vercel.app,ghar-work-backend-gharwork.vercel.app,ghar-work-backend-develop-gharwork.vercel.app",
    ).split(",")
    if host.strip()
]

# APPLICATIONS

INSTALLED_APPS = [
    # Django
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    # Local
    "apps.common",
    "apps.roles",
    "apps.accounts",
    "apps.categories",
    "apps.profiles",
    "apps.job_listings",
    "apps.bookings",
    "apps.chat",
    "apps.administration",
]

# MIDDLEWARE

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]


# URL / APPLICATION CONFIGURATION

ROOT_URLCONF = "config.urls"


TEMPLATES = [
    {
        "BACKEND": ("django.template.backends.django.DjangoTemplates"),
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]


WSGI_APPLICATION = "config.wsgi.application"

ASGI_APPLICATION = "config.asgi.application"


DATABASE_SCHEMA = "gharwork_dev" if ENVIRONMENT == "development" else "gharwork_prod"


DATABASE_NAME = config(
    "DATABASE_NAME",
)

DATABASE_USER = config(
    "DATABASE_USER",
)

DATABASE_PASSWORD = config(
    "DATABASE_PASSWORD",
)

DATABASE_HOST = config(
    "DATABASE_HOST",
    default="localhost",
)

DATABASE_PORT = config(
    "DATABASE_PORT",
    default="5432",
)


DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": DATABASE_NAME,
        "USER": DATABASE_USER,
        "PASSWORD": DATABASE_PASSWORD,
        "HOST": DATABASE_HOST,
        "PORT": DATABASE_PORT,
        "OPTIONS": {
            "options": (f"-c search_path={DATABASE_SCHEMA},public"),
        },
    },
}


# CUSTOM USER MODEL

AUTH_USER_MODEL = "accounts.User"


# DJANGO REST FRAMEWORK

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_RENDERER_CLASSES": ("rest_framework.renderers.JSONRenderer",),
    # PAGINATION
    "DEFAULT_PAGINATION_CLASS": "apps.common.custom_pagination.StandardResultsPagination",
    "PAGE_SIZE": 10,
    "DEFAULT_THROTTLE_RATES": {
        "admin": "240/minute",
        "admin_login": "10/minute",
        "contact_reveal": "60/hour",
        "chat_start": "60/hour",
    },
    "EXCEPTION_HANDLER":"apps.common.api_exception_handler.custom_exception_handler"
}


# JWT
ACCESS_TOKEN_LIFETIME_MINUTES = 60 * 12
SIMPLE_JWT = {
    # Access token lifetime
    "ACCESS_TOKEN_LIFETIME": timedelta(
        minutes=ACCESS_TOKEN_LIFETIME_MINUTES,
    ),
    # Refresh token lifetime
    "REFRESH_TOKEN_LIFETIME": timedelta(
        days=30,
    ),
    # Rotate refresh token after use
    "ROTATE_REFRESH_TOKENS": True,
    # Blacklist old refresh token
    "BLACKLIST_AFTER_ROTATION": True,
    # Update user's last login
    "UPDATE_LAST_LOGIN": True,
    # Authorization header:
    #
    # Authorization: Bearer <token>
    #
    "AUTH_HEADER_TYPES": ("Bearer",),
}


# INTERNATIONALIZATION

LANGUAGE_CODE = "en-us"

TIME_ZONE = "Asia/Karachi"

USE_I18N = True

USE_TZ = True


# STATIC FILES

STATIC_URL = "static/"


# DEFAULT PRIMARY KEY

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# GOOGLE

GOOGLE_CLIENT_ID = config(
    "GOOGLE_CLIENT_ID",
    default="",
)

# SMS GATEWAY ("SMS Gateway for Android", Cloud mode: sms-gate.app)
SMS_DEV_MODE = (ENVIRONMENT == "development" and not config("VERCEL", default=False, cast=bool)
                and config("SMS_DEV_MODE", default=False, cast=bool))
SMS_GATEWAY_URL = config("SMS_GATEWAY_URL", default=config("GATEWAY_URL", default="")).rstrip("/")
SMS_GATEWAY_USERNAME = config("SMS_GATEWAY_USERNAME", default=config("GATEWAY_USERNAME", default=""))
SMS_GATEWAY_SIM_NUMBER = config("SMS_GATEWAY_SIM_NUMBER", default=config("GATEWAY_SIM_NUMBER", default=""))
SMS_GATEWAY_PASSWORD = config("SMS_GATEWAY_PASSWORD", default=config("GATEWAY_PASSWORD", default=""))
SMS_GATEWAY_ACTIVE_WITHIN_HOURS = config("SMS_GATEWAY_ACTIVE_WITHIN_HOURS", default=0, cast=int)

# PRODUCTION SECURITY
WEB_PUSH_PUBLIC_KEY = config("WEB_PUSH_PUBLIC_KEY", default="")
WEB_PUSH_PRIVATE_KEY = config("WEB_PUSH_PRIVATE_KEY", default="")
WEB_PUSH_SUBJECT = config("WEB_PUSH_SUBJECT", default="")
JOB_ALERT_RADIUS_KM = config("JOB_ALERT_RADIUS_KM", default=10.0, cast=float)

# Muvlk's developer application secret never enters a browser response.
MUVLK_ENABLED = config("MUVLK_ENABLED", default=False, cast=bool)
MUVLK_APP_ID = config("MUVLK_APP_ID", default="")
MUVLK_API_KEY = config("MUVLK_API_KEY", default="")
MUVLK_APPLICATION_SECRET = config("MUVLK_APPLICATION_SECRET", default="")
MUVLK_CONTROL_URL = config("MUVLK_CONTROL_URL", default=config("MUVLK_CONTROL_ORIGIN", default="https://muvlk.onrender.com")).rstrip("/")
MUVLK_SIGNALING_URL = config("MUVLK_SIGNALING_URL", default=MUVLK_CONTROL_URL.replace("https://", "wss://").replace("http://", "ws://") + "/v1")
MUVLK_ALLOWED_ORIGINS = [item.strip() for item in config(
    "MUVLK_ALLOWED_ORIGINS", default="https://gharwork-dev.vercel.app,https://gharwork.vercel.app"
).split(",") if item.strip()]
MUVLK_ICE_SERVERS = config("MUVLK_ICE_SERVERS", default="[]", cast=json.loads)
MUVLK_ICE_POLICY = config("MUVLK_ICE_POLICY", default="all")
MUVLK_RETENTION_SECONDS = config("MUVLK_RETENTION_SECONDS", default=2592000, cast=int)
CORS_ALLOW_HEADERS = [*default_headers, "x-muvlk-history"]

if ENVIRONMENT == "production":

    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
