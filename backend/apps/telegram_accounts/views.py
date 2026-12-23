from __future__ import annotations

from django.conf import settings
from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.accounts.serializers import UserSerializer
from apps.authentication import services as auth
from apps.authentication.views import client_ip, device_info
from apps.common.exceptions import ServiceError

from . import services
from .authentication import IsBot
from .init_data import InvalidInitData, validate
from .models import BotKind, TelegramAccount
from .serializers import BotOTPRequestSerializer, BotOTPVerifySerializer, BotRegisterSerializer, MiniAppLoginSerializer


class BotOTPThrottle(SimpleRateThrottle):
    """All bot users share one IP address, so the limit is per Telegram user."""

    scope = "bot_otp"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": f"{request.bot_kind}:{request.telegram_id}"}


class TelegramLoginThrottle(AnonRateThrottle):
    scope = "telegram_login"


class BotView(APIView):
    """Base for calls a bot makes on behalf of a possibly unknown Telegram user."""

    authentication_classes: list = []
    permission_classes = [IsBot]
    throttle_classes: list = []


@extend_schema(tags=["telegram"], responses=None)
class BotSessionView(BotView):
    """Who is this Telegram user?"""

    def get(self, request):
        account = TelegramAccount.objects.select_related("user").filter(bot=request.bot_kind, telegram_id=request.telegram_id).first()
        if account is None:
            return Response({"linked": False})
        if account.is_blocked:  # the user is writing to the bot again
            TelegramAccount.objects.filter(pk=account.pk).update(is_blocked=False)
        return Response({"linked": True, "user": UserSerializer(account.user).data})


@extend_schema(tags=["telegram"], request=BotOTPRequestSerializer, responses=None)
class BotOTPRequestView(BotView):
    throttle_classes = [BotOTPThrottle]

    def post(self, request):
        ser = BotOTPRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        # The bots send only the contact that Telegram confirms as the writer's own number.
        return Response(auth.request_otp(ser.validated_data["phone"], request.bot_kind, owner_known=True))


@extend_schema(tags=["telegram"], request=BotOTPVerifySerializer, responses=None)
class BotOTPVerifyView(BotView):
    throttle_classes = [BotOTPThrottle]

    def post(self, request):
        ser = BotOTPVerifySerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        auth.verify_otp(data["phone"], data["code"], request.bot_kind)
        user = auth.resolve_login_user(data["phone"], request.bot_kind)
        if user is None:
            return Response({"status": "registration_required", "registration_token": auth.create_registration_token(data["phone"])})
        services.link(user, request.bot_kind, request.telegram_id, data["username"])
        return Response({"status": "linked", "user": UserSerializer(user).data})


@extend_schema(tags=["telegram"], request=BotRegisterSerializer, responses=None)
class BotRegisterView(BotView):
    """Finish customer signup. Couriers are created only by an admin."""

    def post(self, request):
        if request.bot_kind != BotKind.CUSTOMER:
            raise ServiceError("Couriers are registered by an administrator.", "COURIER_NOT_AUTHORIZED", status_code=403)
        ser = BotRegisterSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        with transaction.atomic():
            phone = auth.consume_registration_token(data["registration_token"])
            user = User.objects.filter(phone=phone).first()
            if user is None:
                user = User.objects.create_user(phone=phone, full_name=data["full_name"].strip(), role=Role.CUSTOMER)
            services.link(user, BotKind.CUSTOMER, request.telegram_id, data["username"])
        return Response({"status": "linked", "user": UserSerializer(user).data}, status=status.HTTP_201_CREATED)


@extend_schema(tags=["telegram"], request=MiniAppLoginSerializer, responses=None)
class MiniAppLoginView(APIView):
    """Exchange signed Mini App ``initData`` for a normal JWT session."""

    authentication_classes: list = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [TelegramLoginThrottle]

    def post(self, request):
        ser = MiniAppLoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        bot = data["app"]
        token = settings.COURIER_BOT_TOKEN if bot == BotKind.COURIER else settings.CUSTOMER_BOT_TOKEN
        try:
            tg_user = validate(data["init_data"], token, settings.TELEGRAM_INIT_DATA_MAX_AGE_SECONDS)
        except InvalidInitData as exc:
            raise ServiceError("Telegram data is not valid. Reopen the app from the bot.", "INVALID_INIT_DATA", status_code=401) from exc
        account = TelegramAccount.objects.select_related("user").filter(bot=bot, telegram_id=tg_user.id).first()
        if account is None:
            raise ServiceError("Register in the bot first.", "TELEGRAM_NOT_LINKED", status_code=403)
        if auth.resolve_login_user(account.user.phone, bot) is None:
            raise ServiceError("This account is suspended.", "ACCOUNT_SUSPENDED", status_code=403)
        device = device_info(request, {"device_id": data["device_id"] and f"tg-{data['device_id']}", "platform": "telegram"}, bot)
        device.ip = client_ip(request)
        return Response({"status": "authenticated", **auth.issue_tokens(account.user, device), "user": UserSerializer(account.user).data})
