from .base import *  # noqa: F401,F403
from .base import REST_FRAMEWORK

DEBUG = False
SECRET_KEY = "test-secret-key-not-for-production"
SIMPLE_JWT = {**SIMPLE_JWT, "SIGNING_KEY": SECRET_KEY}  # noqa: F405
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
SMS_BACKEND = "apps.authentication.sms.InMemorySMSProvider"
PUSH_BACKEND = "apps.notifications.push.InMemoryPushProvider"
GEOCODER_BACKEND = "apps.addresses.geocoding.NullGeocoder"
KAFKA_ENABLED = False
KAFKA_BOOTSTRAP_SERVERS = "kafka.invalid:9092"
CLICK_GATEWAY = "integrations.click_api.gateways.StubClickGateway"
CLICK_RETURN_URL = "https://app.example.uz/"
CLICK_EXTERNAL_SERVICE_ID = ""
TELEGRAM_BACKEND = "apps.telegram_accounts.client.InMemoryTelegramClient"
CUSTOMER_BOT_TOKEN = "111:customer-test-token"
COURIER_BOT_TOKEN = "222:courier-test-token"
CUSTOMER_BOT_API_SECRET = "customer-bot-api-secret"
COURIER_BOT_API_SECRET = "courier-bot-api-secret"
MINI_APP_URL = "https://app.example.uz"
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_THROTTLE_CLASSES": [],
}
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

MEDIA_ROOT = Path(tempfile.mkdtemp(prefix="volidam-media-"))
PRIVATE_MEDIA_ROOT = Path(tempfile.mkdtemp(prefix="volidam-private-"))
STORAGES = {
    **STORAGES,  # noqa: F405
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": str(MEDIA_ROOT)}},
    "private": {"BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": str(PRIVATE_MEDIA_ROOT), "base_url": None}},
}
LOGGING = {"version": 1, "disable_existing_loggers": False}
