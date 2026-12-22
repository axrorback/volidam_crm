from __future__ import annotations

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.models import Role, User
from apps.accounts.serializers import UserSerializer, UserUpdateSerializer
from apps.audit.services import audit
from apps.common.exceptions import ServiceError

from . import services
from .models import AppKind, UserSession
from .serializers import (
    AuthResultSerializer,
    LogoutSerializer,
    OTPRequestResponseSerializer,
    OTPRequestSerializer,
    OTPVerifySerializer,
    PasswordChangeSerializer,
    RegisterSerializer,
    SessionSerializer,
    StaffLoginSerializer,
)
from .throttles import OTPRequestThrottle, OTPVerifyThrottle, PhoneScopedThrottle, StaffLoginThrottle


def client_ip(request) -> str | None:
    return request.META.get("REMOTE_ADDR")


def device_info(request, data, app: str) -> services.DeviceInfo:
    return services.DeviceInfo(
        app=app,
        device_id=data.get("device_id") or request.headers.get("X-Device-ID", "")[:128],
        platform=data.get("platform", ""),
        user_agent=request.headers.get("User-Agent", "")[:256],
        ip=client_ip(request),
    )


class OTPRequestView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes: list = []
    throttle_classes = [OTPRequestThrottle]

    @extend_schema(request=OTPRequestSerializer, responses=OTPRequestResponseSerializer, tags=["auth"])
    def post(self, request):
        ser = OTPRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        result = services.request_otp(ser.validated_data["phone"], ser.validated_data["app"], client_ip(request))
        result["_message"] = "If the number is eligible, a verification code has been sent."
        return Response(result)


class OTPVerifyView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes: list = []
    throttle_classes = [OTPVerifyThrottle, PhoneScopedThrottle]

    @extend_schema(request=OTPVerifySerializer, responses=AuthResultSerializer, tags=["auth"])
    def post(self, request):
        ser = OTPVerifySerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        phone, app = data["phone"], data["app"]
        services.verify_otp(phone, data["code"], app)
        user = User.objects.filter(phone=phone).first()

        if app == AppKind.COURIER:
            profile = getattr(user, "courier_profile", None) if user else None
            if not user or user.role != Role.COURIER or not user.is_active or not profile or not profile.is_authorized:
                raise ServiceError("This phone number is not authorized for courier access.", "COURIER_NOT_AUTHORIZED", status_code=403)
        elif user is not None:
            if user.role != Role.CUSTOMER:
                raise ServiceError("Use the application that matches your account.", "WRONG_APPLICATION", status_code=403)
            if not user.is_active:
                raise ServiceError("This account is suspended.", "ACCOUNT_SUSPENDED", status_code=403)

        if user is None:
            return Response({"status": "registration_required", "registration_token": services.create_registration_token(phone)})

        tokens = services.issue_tokens(user, device_info(request, data, app))
        return Response({"status": "authenticated", **tokens, "user": UserSerializer(user).data})


class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes: list = []
    throttle_classes = [OTPVerifyThrottle]

    @extend_schema(request=RegisterSerializer, responses={201: AuthResultSerializer}, tags=["auth"])
    def post(self, request):
        from apps.addresses.services import create_address

        ser = RegisterSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        with transaction.atomic():
            phone = services.consume_registration_token(data["registration_token"])
            if User.objects.filter(phone=phone).exists():
                raise ServiceError("An account with this phone already exists.", "ACCOUNT_EXISTS", status_code=409)
            user = User.objects.create_user(phone=phone, full_name=data["full_name"], role=Role.CUSTOMER)
            create_address(user, {**data["address"], "is_default": True})
        tokens = services.issue_tokens(user, device_info(request, data, AppKind.CUSTOMER))
        return Response({"status": "authenticated", **tokens, "user": UserSerializer(user).data}, status=status.HTTP_201_CREATED)


@extend_schema(tags=["auth"])
class RefreshView(TokenRefreshView):
    authentication_classes: list = []


class LogoutView(APIView):
    @extend_schema(request=LogoutSerializer, responses=None, tags=["auth"])
    def post(self, request):
        ser = LogoutSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if ser.validated_data["all_devices"]:
            services.revoke_sessions(request.user, reason="logout_all")
        else:
            try:
                token = RefreshToken(ser.validated_data["refresh"])
                if str(token.get("user_id")) != str(request.user.pk):
                    raise ServiceError("Token does not belong to the current user.", "INVALID_TOKEN")
                sid = token.get("sid")
                token.blacklist()
                if sid:
                    services.revoke_sessions(request.user, reason="logout", session_id=sid)
            except TokenError:
                pass  # already invalid: logout is idempotent
        from apps.notifications.models import Device

        device_id = request.headers.get("X-Device-ID")
        if device_id:
            Device.objects.filter(user=request.user, device_id=device_id).update(is_active=False)
        return Response({"_message": "Logged out."})


class MeView(APIView):
    @extend_schema(responses=UserSerializer, tags=["auth"])
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    @extend_schema(request=UserUpdateSerializer, responses=UserSerializer, tags=["auth"])
    def patch(self, request):
        ser = UserUpdateSerializer(request.user, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(UserSerializer(request.user).data)


class PasswordChangeView(APIView):
    """Password change for staff accounts (OTP-only users have no password)."""

    @extend_schema(request=PasswordChangeSerializer, responses=None, tags=["auth"])
    def post(self, request):
        if request.user.role not in Role.staff_roles():
            raise ServiceError("Password login is only available to staff accounts.", "PASSWORD_NOT_SUPPORTED", status_code=403)
        ser = PasswordChangeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if not request.user.check_password(ser.validated_data["old_password"]):
            raise ServiceError("Current password is incorrect.", "INVALID_PASSWORD")
        validate_password(ser.validated_data["new_password"], request.user)
        request.user.set_password(ser.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        services.revoke_sessions(request.user, reason="password_changed")
        audit(request.user, "auth.password_changed", request.user, request=request)
        return Response({"_message": "Password changed. Please log in again."})


class StaffLoginView(APIView):
    """Password login for OPERATOR / ADMIN / SUPERADMIN (admin web dashboard)."""

    permission_classes = [permissions.AllowAny]
    authentication_classes: list = []
    throttle_classes = [StaffLoginThrottle]

    @extend_schema(request=StaffLoginSerializer, responses=AuthResultSerializer, tags=["auth"])
    def post(self, request):
        ser = StaffLoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = authenticate(request, phone=ser.validated_data["phone"], password=ser.validated_data["password"])
        if user is None or user.role not in Role.staff_roles():
            audit(None, "auth.staff_login_failed", None, request=request, metadata={"phone_suffix": ser.validated_data["phone"][-4:]})
            raise ServiceError("Invalid phone number or password.", "INVALID_CREDENTIALS", status_code=401)
        tokens = services.issue_tokens(
            user, services.DeviceInfo(app="admin", platform="web", user_agent=request.headers.get("User-Agent", "")[:256], ip=client_ip(request))
        )
        audit(user, "auth.staff_login", user, request=request)
        return Response({"status": "authenticated", **tokens, "user": UserSerializer(user).data})


class SessionListView(ListAPIView):
    serializer_class = SessionSerializer

    def get_queryset(self):
        return UserSession.objects.filter(user=self.request.user, revoked_at__isnull=True).order_by("-last_used_at")
