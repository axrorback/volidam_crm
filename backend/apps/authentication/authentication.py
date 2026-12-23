from __future__ import annotations

from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed

from apps.common.logging import user_id_var


class SessionAwareJWTAuthentication(JWTAuthentication):
    """JWT authentication that also rejects tokens from revoked device sessions."""

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, token = result
        from .services import is_session_revoked

        sid = token.get("sid")
        if sid and is_session_revoked(str(sid)):
            raise AuthenticationFailed("Session has been revoked.", code="session_revoked")
        if not user.is_active:
            raise AuthenticationFailed("User is inactive.", code="user_inactive")
        user_id_var.set(str(user.pk))
        return user, token
