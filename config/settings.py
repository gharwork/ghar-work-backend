# config/settings.py

from pathlib import Path
from datetime import timedelta
from decouple import config

# BASE

BASE_DIR = Path(__file__).resolve().parent.parent


# ENVIRONMENT

ENVIRONMENT = config(
    "ENVIRONMENT",
    default="development",
).lower()


if ENVIRONMENT not in {
    "development",
    "production",
}:
    raise ValueError("ENVIRONMENT must be either " "'development' or 'production'.")

# SECURITY

SECRET_KEY = config(
    "SECRET_KEY",
)


DEBUG = ENVIRONMENT == "development"


ALLOWED_HOSTS = [
    host.strip()
    for host in config(
        "ALLOWED_HOSTS",
        default="127.0.0.1,localhost,ghar-work-backend-develop.vercel.app,ghar-work-backend-develop-gharwork.vercel.app",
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


# DATABASE
# Development:
#     gharwork_dev schema
#
# Production:
#     gharwork schema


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
        days=7,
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


# CORS

CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in config(
        "CORS_ALLOWED_ORIGINS",
        default="http://localhost:5173",
    ).split(",")
    if origin.strip()
]


# GOOGLE

GOOGLE_CLIENT_ID = config(
    "GOOGLE_CLIENT_ID",
    default="",
)


# PRODUCTION SECURITY

if ENVIRONMENT == "production":

    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True