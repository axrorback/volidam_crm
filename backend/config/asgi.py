import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
django_asgi_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from django.conf import settings  # noqa: E402

from apps.tracking.middleware import BrowserOriginValidator, JWTAuthMiddleware  # noqa: E402
from apps.tracking.routing import websocket_urlpatterns  # noqa: E402

websocket_origins = [*settings.CORS_ALLOWED_ORIGINS, *filter(None, [settings.MINI_APP_URL])]
application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": BrowserOriginValidator(JWTAuthMiddleware(URLRouter(websocket_urlpatterns)), websocket_origins, allow_all=settings.DEBUG),
    }
)
