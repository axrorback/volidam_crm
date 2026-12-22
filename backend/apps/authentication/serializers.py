from __future__ import annotations

from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken, UntypedToken

from apps.accounts.models import User
from apps.accounts.phone import PhoneNumberField
from apps.accounts.serializers import UserSerializer

from .models import AppKind, UserSession


class OTPRequestSerializer(serializers.Serializer):
    phone = PhoneNumberField()
    app = serializers.ChoiceField(choices=AppKind.choices, default=AppKind.CUSTOMER)


class OTPRequestResponseSerializer(serializers.Serializer):
    challenge_id = serializers.UUIDField()
    expires_in = serializers.IntegerField()
    resend_in = serializers.IntegerField()


class DeviceFieldsMixin(serializers.Serializer):
    device_id = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    platform = serializers.ChoiceField(choices=["ios", "android", "web", ""], required=False, default="")


class OTPVerifySerializer(DeviceFieldsMixin):
    phone = PhoneNumberField()
    code = serializers.RegexField(r"^\d{4,8}$")
    app = serializers.ChoiceField(choices=AppKind.choices, default=AppKind.CUSTOMER)


class AuthResultSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["authenticated", "registration_required"])
    access = serializers.CharField(required=False)
    refresh = serializers.CharField(required=False)
    user = UserSerializer(required=False)
    registration_token = serializers.CharField(required=False)


class RegistrationAddressSerializer(serializers.Serializer):
    title = serializers.ChoiceField(choices=["HOME", "WORK", "OTHER"], default="HOME")
    full_address = serializers.CharField(max_length=500)
    latitude = serializers.FloatField(min_value=-90, max_value=90)
    longitude = serializers.FloatField(min_value=-180, max_value=180)
    entrance = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    floor = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    apartment = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    instructions = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    gps_accuracy = serializers.FloatField(required=False, allow_null=True, min_value=0)


class RegisterSerializer(DeviceFieldsMixin):
    registration_token = serializers.CharField(max_length=128)
    full_name = serializers.CharField(max_length=150, min_length=2)
    address = RegistrationAddressSerializer()


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()
    all_devices = serializers.BooleanField(default=False)


class PasswordChangeSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=10)


class StaffLoginSerializer(serializers.Serializer):
    phone = PhoneNumberField()
    password = serializers.CharField(write_only=True)


class SessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserSession
        fields = ["id", "app", "device_id", "platform", "user_agent", "created_at", "last_used_at", "revoked_at"]


class SessionTokenRefreshSerializer(TokenRefreshSerializer):
    """Refresh with rotation, session binding and reuse detection.

    If an already-rotated (blacklisted) refresh token is presented again, the
    whole device session is revoked: this is the classic refresh-token reuse
    signal of a stolen token.
    """

    def validate(self, attrs):
        from .services import is_session_revoked, revoke_sessions

        raw = attrs["refresh"]
        try:
            untyped = UntypedToken(raw)
        except TokenError as exc:
            raise InvalidToken(str(exc)) from exc
        if untyped.get("token_type") != "refresh":
            raise InvalidToken("Token is not a refresh token")
        jti = untyped.get(api_settings.JTI_CLAIM)
        sid = untyped.get("sid")
        if BlacklistedToken.objects.filter(token__jti=jti).exists():
            if sid:
                user = User.objects.filter(pk=untyped.get(api_settings.USER_ID_CLAIM)).first()
                if user:
                    revoke_sessions(user, reason="refresh_reuse_detected", session_id=sid)
            raise InvalidToken("Refresh token was already used. Please log in again.")
        if sid and is_session_revoked(str(sid)):
            raise InvalidToken("Session has been revoked.")
        user = User.objects.filter(pk=untyped.get(api_settings.USER_ID_CLAIM), is_active=True).first()
        if user is None:
            raise InvalidToken("User is inactive.")

        data = super().validate(attrs)
        new_refresh = RefreshToken(data["refresh"])
        access = new_refresh.access_token
        if sid:
            access["sid"] = sid
            UserSession.objects.filter(id=sid).update(current_jti=new_refresh["jti"], last_used_at=timezone.now())
        access["role"] = user.role
        data["access"] = str(access)
        return data
