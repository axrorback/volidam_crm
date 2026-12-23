"""Base Django settings for Volidam.

All environment-specific values are read from environment variables (see
``.env.example`` in the repository root). Never commit real secrets.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

SECRET_KEY = env("DJANGO_SECRET_KEY", default="insecure-dev-only-change-me")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])

DJANGO_APPS = [
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",
]
THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "drf_spectacular",
    "corsheaders",
    "channels",
]
LOCAL_APPS = [
    "apps.common",
    "apps.accounts",
    "apps.telegram_accounts",
    "apps.authentication",
    "apps.customers",
    "apps.addresses",
    "apps.catalog",
    "apps.inventory",
    "apps.cart",
    "apps.orders",
    "apps.payments",
    "apps.couriers",
    "apps.dispatch",
    "apps.delivery",
    "apps.ratings",
    "apps.tracking",
    "apps.notifications",
    "apps.advertisements",
    "apps.analytics",
    "apps.support",
    "apps.audit",
    "apps.events",
    "apps.adminpanel",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "apps.common.middleware.RequestIDMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = None
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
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

DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default="postgis://volidam:volidam@localhost:5432/volidam",
    )
}
DATABASES["default"]["ENGINE"] = "django.contrib.gis.db.backends.postgis"
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
DATABASES["default"]["ATOMIC_REQUESTS"] = False

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "uz"
TIME_ZONE = env("TIME_ZONE", default="Asia/Tashkent")
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", default=str(BASE_DIR / "media")))
# Private files (delivery proof photos) live outside MEDIA_ROOT and are never
# served by the reverse proxy; they are streamed through authenticated views.
PRIVATE_MEDIA_ROOT = Path(env("PRIVATE_MEDIA_ROOT", default=str(BASE_DIR / "private_media")))

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "private": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": str(PRIVATE_MEDIA_ROOT), "base_url": None},
    },
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
if env("S3_BUCKET_NAME", default=""):
    # S3-compatible storage (MinIO, AWS S3, Cloudflare R2...). Requires the
    # optional `django-storages[s3]` dependency (see docs/deployment.md).
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": env("S3_BUCKET_NAME"),
            "endpoint_url": env("S3_ENDPOINT_URL", default=None),
            "access_key": env("S3_ACCESS_KEY", default=None),
            "secret_key": env("S3_SECRET_KEY", default=None),
            "querystring_auth": False,
            "default_acl": None,
        },
    }
    STORAGES["private"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": env("S3_PRIVATE_BUCKET_NAME", default=env("S3_BUCKET_NAME")),
            "location": "private",
            "endpoint_url": env("S3_ENDPOINT_URL", default=None),
            "access_key": env("S3_ACCESS_KEY", default=None),
            "secret_key": env("S3_SECRET_KEY", default=None),
            "querystring_auth": True,
            "default_acl": "private",
        },
    }

FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
MAX_IMAGE_UPLOAD_BYTES = env.int("MAX_IMAGE_UPLOAD_BYTES", default=8 * 1024 * 1024)

# --------------------------------------------------------------------------
# REST framework
# --------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.telegram_accounts.authentication.BotUserAuthentication",
        "apps.authentication.authentication.SessionAwareJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["apps.common.renderers.EnvelopeJSONRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.FormParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.common.exceptions.envelope_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": env("THROTTLE_ANON", default="60/min"),
        "user": env("THROTTLE_USER", default="600/min"),
        "otp_request": env("THROTTLE_OTP_REQUEST", default="5/min"),
        "otp_verify": env("THROTTLE_OTP_VERIFY", default="10/min"),
        "admin_login": env("THROTTLE_ADMIN_LOGIN", default="10/min"),
        "bot_otp": env("THROTTLE_BOT_OTP", default="6/min"),
        "telegram_login": env("THROTTLE_TELEGRAM_LOGIN", default="120/min"),
        "location": env("THROTTLE_LOCATION", default="30/min"),
    },
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env.int("JWT_ACCESS_MINUTES", default=15)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env.int("JWT_REFRESH_DAYS", default=30)),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": False,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": env("JWT_SIGNING_KEY", default=SECRET_KEY),
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
    "TOKEN_REFRESH_SERIALIZER": "apps.authentication.serializers.SessionTokenRefreshSerializer",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Volidam API",
    "DESCRIPTION": (
        "Water delivery marketplace API. Every JSON response is wrapped in an "
        "envelope: `{success, data, message}` or `{success: false, error: {code, message, details}}`. "
        "Authenticate with `Authorization: Bearer <access token>`."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": r"/api/v1",
    "ENUM_NAME_OVERRIDES": {},
    "DISABLE_ERRORS_AND_WARNINGS": True,
}

CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=["http://localhost:5173"])
CORS_ALLOW_HEADERS = (
    "accept",
    "authorization",
    "content-type",
    "idempotency-key",
    "x-request-id",
    "x-device-id",
)

# --------------------------------------------------------------------------
# Redis, cache, channels, celery
# --------------------------------------------------------------------------
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
        "KEY_PREFIX": "volidam",
    }
}

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        # An idle WebSocket waits 5 seconds per read. redis-py's own default timeout is
        # also 5 seconds and would close the socket first, so allow longer.
        "CONFIG": {"hosts": [{"address": REDIS_URL, "socket_timeout": 20}], "capacity": 1500, "expiry": 30},
    }
}

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default=REDIS_URL)
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default=None)
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=False)
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "publish-outbox": {"task": "apps.events.tasks.publish_outbox", "schedule": 2.0},
    "dispatch-sweep": {"task": "apps.dispatch.tasks.dispatch_sweep", "schedule": 10.0},
    "expire-unpaid-orders": {"task": "apps.orders.tasks.expire_unpaid_orders", "schedule": 60.0},
    "check-inactive-couriers": {"task": "apps.couriers.tasks.check_inactive_couriers", "schedule": 60.0},
    "purge-location-history": {"task": "apps.couriers.tasks.purge_location_history", "schedule": 3600.0},
    "send-scheduled-broadcasts": {"task": "apps.notifications.tasks.send_due_broadcasts", "schedule": 30.0},
    "cleanup-expired-otp": {"task": "apps.authentication.tasks.cleanup_expired_challenges", "schedule": 3600.0},
}

# --------------------------------------------------------------------------
# Kafka (transactional outbox transport)
# --------------------------------------------------------------------------
# Domain events (outbox) go through Kafka only when enabled; otherwise the relay
# runs the handlers in-process. The payment.click consumer does not depend on it.
KAFKA_ENABLED = env.bool("KAFKA_ENABLED", default=False)
KAFKA_BOOTSTRAP_SERVERS = env("KAFKA_BOOTSTRAP_SERVERS", default="")
KAFKA_CLIENT_ID = env("KAFKA_CLIENT_ID", default="volidam-backend")
KAFKA_SECURITY_PROTOCOL = env("KAFKA_SECURITY_PROTOCOL", default="PLAINTEXT")
KAFKA_SASL_MECHANISM = env("KAFKA_SASL_MECHANISM", default="")
KAFKA_SASL_USERNAME = env("KAFKA_SASL_USERNAME", default="")
KAFKA_SASL_PASSWORD = env("KAFKA_SASL_PASSWORD", default="")
KAFKA_SSL_CA_LOCATION = env("KAFKA_SSL_CA_LOCATION", default="")
KAFKA_TOPIC_PREFIX = env("KAFKA_TOPIC_PREFIX", default="volidam")
KAFKA_PAYMENT_TOPIC = env("KAFKA_PAYMENT_TOPIC", default="payment.click")
KAFKA_PAYMENT_GROUP = env("KAFKA_PAYMENT_GROUP", default="volidam.payment-consumer")
OUTBOX_MAX_RETRIES = env.int("OUTBOX_MAX_RETRIES", default=10)
OUTBOX_BATCH_SIZE = env.int("OUTBOX_BATCH_SIZE", default=100)

# --------------------------------------------------------------------------
# Authentication / OTP
# --------------------------------------------------------------------------
OTP_LENGTH = env.int("OTP_LENGTH", default=6)
OTP_TTL_SECONDS = env.int("OTP_TTL_SECONDS", default=180)
OTP_MAX_ATTEMPTS = env.int("OTP_MAX_ATTEMPTS", default=5)
OTP_RESEND_COOLDOWN_SECONDS = env.int("OTP_RESEND_COOLDOWN_SECONDS", default=60)
OTP_MAX_PER_HOUR = env.int("OTP_MAX_PER_HOUR", default=5)
REGISTRATION_TOKEN_TTL_SECONDS = env.int("REGISTRATION_TOKEN_TTL_SECONDS", default=900)
PHONE_DEFAULT_REGION = env("PHONE_DEFAULT_REGION", default="UZ")
# Phone numbers allowed to log in with a fixed code (store reviewers / QA).
# Format: "+998900000001:123456,+998900000002:654321". Leave empty in production.
OTP_TEST_NUMBERS = env("OTP_TEST_NUMBERS", default="")

SMS_BACKEND = env("SMS_BACKEND", default="apps.authentication.sms.ConsoleSMSProvider")
ESKIZ_EMAIL = env("ESKIZ_EMAIL", default="")
ESKIZ_PASSWORD = env("ESKIZ_PASSWORD", default="")
ESKIZ_SENDER = env("ESKIZ_SENDER", default="4546")
ESKIZ_BASE_URL = env("ESKIZ_BASE_URL", default="https://notify.eskiz.uz/api")

# --------------------------------------------------------------------------
# Click
# --------------------------------------------------------------------------
# Volidam uses the owner's ready-made Click API through an adapter
# (integrations/click_api). Results arrive only on the payment.click topic.
CLICK_GATEWAY = env("CLICK_GATEWAY", default="integrations.click_api.gateways.UnconfiguredClickGateway")
CLICK_RETURN_URL = env("CLICK_RETURN_URL", default="")
CLICK_API_CREATE_URL = env("CLICK_API_CREATE_URL", default="")

# --------------------------------------------------------------------------
# Telegram
# --------------------------------------------------------------------------
CUSTOMER_BOT_TOKEN = env("CUSTOMER_BOT_TOKEN", default="")
COURIER_BOT_TOKEN = env("COURIER_BOT_TOKEN", default="")
# Shared secrets that the bot processes use to call this API.
CUSTOMER_BOT_API_SECRET = env("CUSTOMER_BOT_API_SECRET", default="")
COURIER_BOT_API_SECRET = env("COURIER_BOT_API_SECRET", default="")
MINI_APP_URL = env("MINI_APP_URL", default="")
TELEGRAM_API_BASE = env("TELEGRAM_API_BASE", default="https://api.telegram.org")
TELEGRAM_BACKEND = env("TELEGRAM_BACKEND", default="apps.telegram_accounts.client.HttpTelegramClient")
TELEGRAM_INIT_DATA_MAX_AGE_SECONDS = env.int("TELEGRAM_INIT_DATA_MAX_AGE_SECONDS", default=86400)

# --------------------------------------------------------------------------
# Firebase / push
# --------------------------------------------------------------------------
PUSH_BACKEND = env("PUSH_BACKEND", default="apps.notifications.push.LoggingPushProvider")
FIREBASE_CREDENTIALS_FILE = env("FIREBASE_CREDENTIALS_FILE", default="")

# --------------------------------------------------------------------------
# Geo
# --------------------------------------------------------------------------
GEOCODER_BACKEND = env("GEOCODER_BACKEND", default="apps.addresses.geocoding.NominatimGeocoder")
NOMINATIM_URL = env("NOMINATIM_URL", default="https://nominatim.openstreetmap.org")
GEOCODER_USER_AGENT = env("GEOCODER_USER_AGENT", default="volidam-backend/1.0")

HEALTH_CHECK_TOKEN = env("HEALTH_CHECK_TOKEN", default="")

# --------------------------------------------------------------------------
# Logging (structured JSON, sensitive data redacted)
# --------------------------------------------------------------------------
LOG_LEVEL = env("LOG_LEVEL", default="INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_context": {"()": "apps.common.logging.RequestContextFilter"},
        "redact": {"()": "apps.common.logging.RedactingFilter"},
    },
    "formatters": {
        "json": {
            "()": "pythonjsonlogger.json.JsonFormatter",
            "fmt": "%(asctime)s %(levelname)s %(name)s %(message)s %(request_id)s %(service)s",
            "rename_fields": {"asctime": "timestamp", "levelname": "level"},
        }
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["request_context", "redact"],
        }
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
        "django.server": {"level": "INFO"},
    },
}

SENTRY_DSN = env("SENTRY_DSN", default="")
if SENTRY_DSN:
    import sentry_sdk

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        environment=env("SENTRY_ENVIRONMENT", default="production"),
        traces_sample_rate=env.float("SENTRY_TRACES_SAMPLE_RATE", default=0.05),
        send_default_pii=False,
    )

SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
AUTHENTICATION_BACKENDS = ["apps.authentication.backends.PhoneBackend"]
