import pytest
import requests
from django.core.cache import cache

from apps.accounts.models import Role, User
from apps.authentication.models import OTPChallenge, UserSession
from apps.authentication.services import OTP_SMS_TEXT
from apps.authentication.sms import EskizSMSProvider, InMemorySMSProvider

from .conftest import client_for

pytestmark = pytest.mark.django_db
PHONE = "+998901234567"


def _code():
    return InMemorySMSProvider.outbox[-1][1].split("kodi: ")[1].split(".")[0]


def test_otp_sms_matches_the_template_approved_by_eskiz():
    assert OTP_SMS_TEXT.format(code="690431") == (
        "volidam.co.uz saytida ro'yxatdan o'tishni tasdiqlash uchun tasdiqlash kodi: 690431. Kodni hech kimga bermang."
    )


def _register(api, phone=PHONE):
    assert api.post("/api/v1/auth/otp/request/", {"phone": phone}, format="json").status_code == 200
    r = api.post("/api/v1/auth/otp/verify/", {"phone": phone, "code": _code(), "device_id": "dev-1"}, format="json")
    assert r.json()["data"]["status"] == "registration_required"
    token = r.json()["data"]["registration_token"]
    r = api.post("/api/v1/auth/register/", {
        "registration_token": token, "full_name": "Test User", "device_id": "dev-1", "platform": "android",
        "address": {"full_address": "Toshkent", "latitude": 41.31, "longitude": 69.28},
    }, format="json")
    assert r.status_code == 201, r.content
    return r.json()["data"]


def test_customer_registration_flow(api):
    data = _register(api)
    assert data["status"] == "authenticated" and data["access"] and data["refresh"]
    user = User.objects.get(phone=PHONE)
    assert user.role == Role.CUSTOMER and user.addresses.get().is_default
    # OTP is stored hashed, never in plain text
    ch = OTPChallenge.objects.get(phone=PHONE)
    assert InMemorySMSProvider.outbox[-1][1].split("kodi: ")[1][:6] not in ch.code_hash


def test_phone_normalization(api):
    r = api.post("/api/v1/auth/otp/request/", {"phone": "90 123 45 67"}, format="json")
    assert r.status_code == 200
    assert OTPChallenge.objects.filter(phone=PHONE).exists()
    assert api.post("/api/v1/auth/otp/request/", {"phone": "12"}, format="json").status_code == 400


def test_existing_user_login_and_me(api):
    _register(api)
    OTPChallenge.objects.all().delete()
    api.post("/api/v1/auth/otp/request/", {"phone": PHONE}, format="json")
    r = api.post("/api/v1/auth/otp/verify/", {"phone": PHONE, "code": _code()}, format="json")
    data = r.json()["data"]
    assert data["status"] == "authenticated"
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {data['access']}")
    me = api.get("/api/v1/auth/me/")
    assert me.json()["data"]["phone"] == PHONE


def test_wrong_code_and_attempt_limit(api, settings):
    api.post("/api/v1/auth/otp/request/", {"phone": PHONE}, format="json")
    for _ in range(settings.OTP_MAX_ATTEMPTS):
        r = api.post("/api/v1/auth/otp/verify/", {"phone": PHONE, "code": "000000" if _code() != "000000" else "111111"}, format="json")
        assert r.json()["error"]["code"] == "INVALID_OTP"
    r = api.post("/api/v1/auth/otp/verify/", {"phone": PHONE, "code": _code()}, format="json")
    assert r.json()["error"]["code"] == "OTP_ATTEMPTS_EXCEEDED"


def test_resend_cooldown(api):
    assert api.post("/api/v1/auth/otp/request/", {"phone": PHONE}, format="json").status_code == 200
    r = api.post("/api/v1/auth/otp/request/", {"phone": PHONE}, format="json")
    assert r.status_code == 429 and r.json()["error"]["code"] == "OTP_COOLDOWN"


def test_expired_otp(api):
    from datetime import timedelta

    from django.utils import timezone

    api.post("/api/v1/auth/otp/request/", {"phone": PHONE}, format="json")
    OTPChallenge.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    r = api.post("/api/v1/auth/otp/verify/", {"phone": PHONE, "code": _code()}, format="json")
    assert r.json()["error"]["code"] == "OTP_EXPIRED"


def test_unauthorized_courier_is_not_enumerable(api, admin_user, sys_settings):
    from .conftest import make_courier

    make_courier(admin_user, "+998971000099", online=False)
    unknown = "+998971000098"
    r1 = api.post("/api/v1/auth/otp/request/", {"phone": unknown, "app": "courier"}, format="json")
    r2 = api.post("/api/v1/auth/otp/request/", {"phone": "+998971000099", "app": "courier"}, format="json")
    assert r1.status_code == r2.status_code == 200
    assert set(r1.json()["data"]) == set(r2.json()["data"])
    assert len(InMemorySMSProvider.outbox) == 1  # SMS only to the authorized courier
    r = api.post("/api/v1/auth/otp/verify/", {"phone": unknown, "code": "123456", "app": "courier"}, format="json")
    assert r.json()["error"]["code"] == "INVALID_OTP"


def test_authorized_courier_login_and_revocation(api, admin_user, sys_settings):
    from apps.couriers.models import CourierProfile
    from apps.couriers.services import set_authorization

    from .conftest import make_courier

    courier = make_courier(admin_user, "+998971000077", online=False)
    api.post("/api/v1/auth/otp/request/", {"phone": courier.phone, "app": "courier"}, format="json")
    r = api.post("/api/v1/auth/otp/verify/", {"phone": courier.phone, "code": _code(), "app": "courier"}, format="json")
    data = r.json()["data"]
    assert data["status"] == "authenticated" and data["user"]["role"] == "COURIER"
    set_authorization(CourierProfile.objects.get(user=courier), False, admin_user)
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {data['access']}")
    assert api.get("/api/v1/courier/profile/").status_code == 401  # session revoked


def test_customer_cannot_become_courier_by_role_field(api):
    api.post("/api/v1/auth/otp/request/", {"phone": PHONE, "app": "customer", "role": "COURIER"}, format="json")
    r = api.post("/api/v1/auth/otp/verify/", {"phone": PHONE, "code": _code(), "role": "COURIER"}, format="json")
    token = r.json()["data"]["registration_token"]
    r = api.post("/api/v1/auth/register/", {"registration_token": token, "full_name": "X Y", "role": "ADMIN",
                                            "address": {"full_address": "a", "latitude": 41, "longitude": 69}}, format="json")
    assert r.json()["data"]["user"]["role"] == "CUSTOMER"


def test_customer_cannot_log_into_courier_app(api):
    _register(api)
    OTPChallenge.objects.all().delete()
    api.post("/api/v1/auth/otp/request/", {"phone": PHONE, "app": "courier"}, format="json")
    assert len(InMemorySMSProvider.outbox) == 1  # no SMS for courier app


def test_refresh_rotation_and_reuse_detection(api):
    data = _register(api)
    r = api.post("/api/v1/auth/refresh/", {"refresh": data["refresh"]}, format="json")
    assert r.status_code == 200
    new = r.json()["data"]
    assert new["refresh"] != data["refresh"]
    # Re-using the old refresh token revokes the whole session
    r = api.post("/api/v1/auth/refresh/", {"refresh": data["refresh"]}, format="json")
    assert r.status_code == 401
    assert UserSession.objects.get().revoked_at is not None
    r = api.post("/api/v1/auth/refresh/", {"refresh": new["refresh"]}, format="json")
    assert r.status_code == 401


def test_logout_revokes_session(api):
    data = _register(api)
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {data['access']}")
    assert api.post("/api/v1/auth/logout/", {"refresh": data["refresh"]}, format="json").status_code == 200
    assert api.get("/api/v1/auth/me/").status_code == 401
    api.credentials()
    assert api.post("/api/v1/auth/refresh/", {"refresh": data["refresh"]}, format="json").status_code == 401


def test_staff_login(api, admin_user, customer):
    r = api.post("/api/v1/auth/staff/login/", {"phone": admin_user.phone, "password": "Str0ng-Pass-123"}, format="json")
    assert r.status_code == 200 and r.json()["data"]["user"]["role"] == "ADMIN"
    r = api.post("/api/v1/auth/staff/login/", {"phone": admin_user.phone, "password": "wrong"}, format="json")
    assert r.status_code == 401
    assert client_for(customer).post("/api/v1/auth/password/change/", {"old_password": "x", "new_password": "y" * 12}, format="json").status_code == 403


def test_error_envelope_format(api):
    r = api.get("/api/v1/auth/me/")
    body = r.json()
    assert body["success"] is False and body["error"]["code"] == "NOT_AUTHENTICATED"


# --- Eskiz ----------------------------------------------------------------------

class FakeEskiz:
    def __init__(self, status, body):
        self.status_code, self.body = status, body

    def json(self):
        return self.body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(response=self)


@pytest.mark.parametrize(("login", "send", "ok", "error"), [
    ((200, {"data": {"token": "t"}}), (200, {"id": "abc", "status": "waiting"}), True, ""),
    ((401, {}), None, False, "login: HTTP 401"),
    ((200, {"data": {"token": "t"}}), (400, {"message": "Matn 690431 tasdiqlanmagan"}), False, "HTTP 400 Matn ****** tasdiqlanmagan"),
])
def test_eskiz_explains_failures_without_the_code(monkeypatch, login, send, ok, error):
    cache.clear()
    monkeypatch.setattr("apps.authentication.sms.requests.post", lambda url, **kw: FakeEskiz(*(login if url.endswith("/auth/login") else send)))
    result = EskizSMSProvider().send("+998901234567", "text")
    assert (result.ok, result.error) == (ok, error)
