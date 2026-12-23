from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Role, User
from apps.common.exceptions import ServiceError
from apps.common.logging import mask_phone

from .models import AppKind, OTPChallenge, RegistrationChallenge, SMSLog, UserSession
from .sms import get_sms_provider

# Approved template in the Eskiz cabinet. Eskiz rejects any other wording, so
# get a new text approved there before changing even one character here.
OTP_SMS_TEXT = "volidam.co.uz saytida ro'yxatdan o'tishni tasdiqlash uchun tasdiqlash kodi: {code}. Kodni hech kimga bermang."

logger = logging.getLogger(__name__)


class OTPError(ServiceError):
    code = "INVALID_OTP"
    message = "The verification code is invalid or has expired."


def _hmac(value: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def hash_code(challenge_id, phone: str, code: str) -> str:
    return _hmac(f"otp:{challenge_id}:{phone}:{code}")


def _test_numbers() -> dict[str, str]:
    result = {}
    for pair in filter(None, (settings.OTP_TEST_NUMBERS or "").split(",")):
        phone, _, code = pair.partition(":")
        if phone and code:
            result[phone.strip()] = code.strip()
    return result


def generate_code() -> str:
    return "".join(secrets.choice("0123456789") for _ in range(settings.OTP_LENGTH))


def _is_phone_allowed_for_app(phone: str, app: str) -> bool:
    if app == AppKind.CUSTOMER:
        user = User.objects.filter(phone=phone).only("role", "is_active").first()
        return user is None or (user.role == Role.CUSTOMER and user.is_active)
    user = User.objects.filter(phone=phone, role=Role.COURIER, is_active=True).select_related("courier_profile").first()
    profile = getattr(user, "courier_profile", None) if user else None
    return bool(profile and profile.is_authorized)


def request_otp(phone: str, app: str, ip: str | None = None, *, owner_known: bool = False) -> dict:
    """Create an OTP challenge and send the SMS.

    By default the response never reveals whether the phone belongs to a user or
    an authorized courier (anti-enumeration). With ``owner_known`` the caller has
    proof that the phone is the requester's own, as a contact shared in Telegram
    is, so a refusal or a failed SMS is reported instead of "code sent".
    """
    if owner_known:
        resolve_login_user(phone, app)
    now = timezone.now()
    last = OTPChallenge.objects.filter(phone=phone, app=app).order_by("-created_at").first()
    if last and (now - last.created_at).total_seconds() < settings.OTP_RESEND_COOLDOWN_SECONDS:
        wait = settings.OTP_RESEND_COOLDOWN_SECONDS - int((now - last.created_at).total_seconds())
        raise ServiceError(
            "Please wait before requesting a new code.", "OTP_COOLDOWN", status_code=429,
            details={"retry_after": wait},
        )
    hour_count = OTPChallenge.objects.filter(phone=phone, created_at__gte=now - timedelta(hours=1)).count()
    if hour_count >= settings.OTP_MAX_PER_HOUR:
        raise ServiceError("Too many verification requests. Try again later.", "OTP_RATE_LIMITED", status_code=429)

    deliverable = _is_phone_allowed_for_app(phone, app)
    fixed = _test_numbers().get(phone)
    code = fixed or generate_code()
    challenge = OTPChallenge(
        phone=phone,
        app=app,
        expires_at=now + timedelta(seconds=settings.OTP_TTL_SECONDS),
        max_attempts=settings.OTP_MAX_ATTEMPTS,
        deliverable=deliverable,
        ip_address=ip,
    )
    challenge.code_hash = hash_code(challenge.id, phone, code)
    challenge.save()

    if deliverable and not fixed:
        provider = get_sms_provider()
        log = SMSLog.objects.create(phone_masked=mask_phone(phone), provider=provider.name)
        message = OTP_SMS_TEXT.format(code=code)
        result = provider.send(phone, message)
        log.status = SMSLog.Status.SENT if result.ok else SMSLog.Status.FAILED
        log.provider_message_id = result.provider_message_id
        log.error = result.error[:255]
        log.save(update_fields=["status", "provider_message_id", "error", "updated_at"])
        if not result.ok:
            logger.warning("OTP SMS delivery failed", extra={"provider": provider.name, "error": result.error})
            if owner_known:
                challenge.delete()  # the code never left, so the resend cooldown must not apply
                raise ServiceError("The SMS could not be sent. Try again later.", "SMS_NOT_SENT", status_code=503)
    return {
        "challenge_id": str(challenge.id),
        "expires_in": settings.OTP_TTL_SECONDS,
        "resend_in": settings.OTP_RESEND_COOLDOWN_SECONDS,
    }


def verify_otp(phone: str, code: str, app: str) -> OTPChallenge:
    with transaction.atomic():
        challenge = (
            OTPChallenge.objects.select_for_update()
            .filter(phone=phone, app=app, consumed_at__isnull=True)
            .order_by("-created_at")
            .first()
        )
        if challenge is None or challenge.is_expired:
            raise OTPError("The verification code has expired. Request a new one.", "OTP_EXPIRED")
        if challenge.attempts >= challenge.max_attempts:
            raise OTPError("Too many incorrect attempts. Request a new code.", "OTP_ATTEMPTS_EXCEEDED")
        challenge.attempts += 1
        valid = hmac.compare_digest(challenge.code_hash, hash_code(challenge.id, phone, code))
        if valid and challenge.deliverable:
            challenge.consumed_at = timezone.now()
        challenge.save(update_fields=["attempts", "consumed_at"])
    if not valid or not challenge.deliverable:
        raise OTPError()
    return challenge


def resolve_login_user(phone: str, app: str) -> User | None:
    """Return the account allowed to log in to ``app`` or None if the phone is new.

    Call only after the phone was verified. Raises when the account exists but
    may not use this application.
    """
    user = User.objects.filter(phone=phone).first()
    if app == AppKind.COURIER:
        profile = getattr(user, "courier_profile", None) if user else None
        if not user or user.role != Role.COURIER or not user.is_active or not profile or not profile.is_authorized:
            raise ServiceError("This phone number is not authorized for courier access.", "COURIER_NOT_AUTHORIZED", status_code=403)
        return user
    if user is None:
        return None
    if user.role != Role.CUSTOMER:
        raise ServiceError("Use the application that matches your account.", "WRONG_APPLICATION", status_code=403)
    if not user.is_active:
        raise ServiceError("This account is suspended.", "ACCOUNT_SUSPENDED", status_code=403)
    return user


def create_registration_token(phone: str) -> str:
    token = secrets.token_urlsafe(32)
    RegistrationChallenge.objects.create(
        phone=phone,
        token_hash=_hmac(f"reg:{token}"),
        expires_at=timezone.now() + timedelta(seconds=settings.REGISTRATION_TOKEN_TTL_SECONDS),
    )
    return token


def consume_registration_token(token: str) -> str:
    with transaction.atomic():
        challenge = (
            RegistrationChallenge.objects.select_for_update()
            .filter(token_hash=_hmac(f"reg:{token}"), used_at__isnull=True)
            .first()
        )
        if challenge is None or challenge.expires_at <= timezone.now():
            raise ServiceError("Registration session expired. Verify your phone again.", "REGISTRATION_EXPIRED")
        challenge.used_at = timezone.now()
        challenge.save(update_fields=["used_at"])
        return challenge.phone


@dataclass
class DeviceInfo:
    app: str = "customer"
    device_id: str = ""
    platform: str = ""
    user_agent: str = ""
    ip: str | None = None


def issue_tokens(user: User, device: DeviceInfo) -> dict:
    """Start a new device session and return a JWT pair bound to it."""
    if device.device_id:
        # One live session per user+device: log the old one out.
        revoke_sessions(user, reason="replaced", device_id=device.device_id)
    session = UserSession.objects.create(
        user=user,
        app=device.app,
        device_id=device.device_id[:128],
        platform=device.platform[:16],
        user_agent=device.user_agent[:256],
        ip_address=device.ip,
    )
    refresh = RefreshToken.for_user(user)
    refresh["sid"] = str(session.id)
    refresh["role"] = user.role
    session.current_jti = refresh["jti"]
    session.save(update_fields=["current_jti"])
    access = refresh.access_token
    access["sid"] = str(session.id)
    access["role"] = user.role
    User.objects.filter(pk=user.pk).update(last_login=timezone.now())
    return {"access": str(access), "refresh": str(refresh), "session_id": str(session.id)}


def revoke_sessions(user: User, reason: str, device_id: str | None = None, session_id=None) -> int:
    from django.core.cache import cache
    from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

    qs = UserSession.objects.filter(user=user, revoked_at__isnull=True)
    if device_id is not None:
        qs = qs.filter(device_id=device_id)
    if session_id is not None:
        qs = qs.filter(id=session_id)
    sessions = list(qs)
    now = timezone.now()
    for session in sessions:
        session.revoked_at = now
        session.revoke_reason = reason[:64]
        session.save(update_fields=["revoked_at", "revoke_reason"])
        cache.set(f"session-revoked:{session.id}", True, 60 * 60 * 24 * 31)
        if session.current_jti:
            token = OutstandingToken.objects.filter(jti=session.current_jti).first()
            if token:
                BlacklistedToken.objects.get_or_create(token=token)
    return len(sessions)


def is_session_revoked(session_id: str) -> bool:
    from django.core.cache import cache

    key = f"session-revoked:{session_id}"
    cached = cache.get(key)
    if cached is not None:
        return bool(cached)
    revoked = UserSession.objects.filter(id=session_id, revoked_at__isnull=False).exists()
    cache.set(key, revoked, 60)
    return revoked
