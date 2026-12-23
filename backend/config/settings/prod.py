from .base import *  # noqa: F401,F403
from .base import ALLOWED_HOSTS, CLICK_GATEWAY, SECRET_KEY, env

DEBUG = False
# The container health check calls 127.0.0.1 and the bots call "backend". Without a
# healthy backend Compose never starts the bots, so this must not depend on .env.
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "127.0.0.1", "backend"]
if SECRET_KEY.startswith("insecure"):
    raise RuntimeError("DJANGO_SECRET_KEY must be set in production")
if "Stub" in CLICK_GATEWAY:
    raise RuntimeError("The stub Click gateway must not be used in production")

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
SECURE_REDIRECT_EXEMPT = [r"^health/"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_REFERRER_POLICY = "same-origin"
