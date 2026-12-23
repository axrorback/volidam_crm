"""JWT authentication for WebSocket connections.

Clients pass the access token either as ``?token=<jwt>`` or as the
``Sec-WebSocket-Protocol`` value ``bearer.<jwt>``.
"""

from __future__ import annotations

from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from django.contrib.auth.models import AnonymousUser


@database_sync_to_async
def _user_from_token(raw: str):
    from rest_framework_simplejwt.exceptions import TokenError
    from rest_framework_simplejwt.tokens import AccessToken

    from apps.accounts.models import User
    from apps.authentication.services import is_session_revoked

    try:
        token = AccessToken(raw)
    except TokenError:
        return AnonymousUser()
    sid = token.get("sid")
    if sid and is_session_revoked(str(sid)):
        return AnonymousUser()
    user = User.objects.filter(pk=token.get("user_id"), is_active=True).select_related("courier_profile").first()
    return user or AnonymousUser()


class JWTAuthMiddleware(BaseMiddleware):
    async def __call__(self, scope, receive, send):
        token = None
        qs = parse_qs(scope.get("query_string", b"").decode())
        if qs.get("token"):
            token = qs["token"][0]
        else:
            for name, value in scope.get("headers", []):
                if name == b"sec-websocket-protocol":
                    for proto in value.decode().split(","):
                        proto = proto.strip()
                        if proto.startswith("bearer."):
                            token = proto[len("bearer."):]
        scope["user"] = await _user_from_token(token) if token else AnonymousUser()
        return await super().__call__(scope, receive, send)


class BrowserOriginValidator:
    """Reject browser WebSocket handshakes from unknown origins (CSWSH).

    Native mobile clients usually send no Origin header and are allowed; they
    still need a valid JWT.
    """

    def __init__(self, app, allowed_origins, allow_all: bool = False):
        self.app = app
        self.allowed = {o.rstrip("/") for o in allowed_origins}
        self.allow_all = allow_all

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket" and not self.allow_all:
            origin = next((v.decode() for k, v in scope.get("headers", []) if k == b"origin"), None)
            if origin and origin.rstrip("/") not in self.allowed:
                from channels.security.websocket import WebsocketDenier

                denier = WebsocketDenier()
                return await denier(scope, receive, send)
        return await self.app(scope, receive, send)
