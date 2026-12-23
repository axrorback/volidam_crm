import json
import time
from urllib.parse import urlencode

import pytest
from django.db import transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.authentication.models import SMSLog
from apps.authentication.sms import InMemorySMSProvider, SMSResult
from apps.common.geo import make_point
from apps.couriers.services import set_authorization
from apps.delivery.models import DeliveryProof
from apps.delivery.services import review_proof
from apps.dispatch.engine import run_dispatch
from apps.dispatch.services import accept_offer, admin_assign, expire_offers
from apps.notifications.models import Notification
from apps.orders.services import cancel_order
from apps.telegram_accounts.client import InMemoryTelegramClient, TelegramBlocked, TelegramRetry
from apps.telegram_accounts.init_data import InvalidInitData, sign, validate
from apps.telegram_accounts.models import TelegramAccount, TelegramDelivery
from apps.telegram_accounts.services import link
from apps.telegram_accounts.tasks import send_telegram_notification

from .conftest import client_for, make_courier, pay_with_click, place_order, run_outbox

pytestmark = pytest.mark.django_db
SENT = InMemoryTelegramClient.SENT
SECRETS = {"customer": "customer-bot-api-secret", "courier": "courier-bot-api-secret"}


def bot(kind="customer", telegram_id=501) -> APIClient:
    c = APIClient()
    c.credentials(HTTP_X_BOT_SECRET=SECRETS[kind], HTTP_X_TELEGRAM_USER=str(telegram_id))
    return c


def last_code() -> str:
    return "".join(ch for ch in InMemorySMSProvider.outbox[-1][1] if ch.isdigit())


def login(client, phone):
    assert client.post("/api/v1/bot/otp/request/", {"phone": phone}).status_code == 200
    return client.post("/api/v1/bot/otp/verify/", {"phone": phone, "code": last_code()})


# --- onboarding ----------------------------------------------------------------

def test_new_customer_registers_once_and_uses_the_api_as_himself():
    c = bot()
    assert c.get("/api/v1/bot/session/").json()["data"] == {"linked": False}
    assert c.get("/api/v1/orders/").json()["error"]["code"] == "TELEGRAM_NOT_LINKED"
    data = login(c, "+998901234567").json()["data"]
    assert data["status"] == "registration_required"
    body = {"registration_token": data["registration_token"], "full_name": "Ali Valiyev"}
    assert c.post("/api/v1/bot/register/", body).status_code == 201
    assert c.post("/api/v1/bot/register/", body).json()["error"]["code"] == "REGISTRATION_EXPIRED"
    assert c.get("/api/v1/bot/session/").json()["data"]["user"]["full_name"] == "Ali Valiyev"
    assert c.get("/api/v1/orders/").status_code == 200


def test_existing_customer_is_linked_without_a_new_profile(customer):
    assert login(bot(), customer.phone).json()["data"]["status"] == "linked"
    assert User.objects.filter(phone=customer.phone).count() == 1


def test_wrong_code_does_not_link(customer):
    c = bot()
    c.post("/api/v1/bot/otp/request/", {"phone": customer.phone})
    wrong = "000000" if last_code() != "000000" else "111111"
    assert c.post("/api/v1/bot/otp/verify/", {"phone": customer.phone, "code": wrong}).json()["error"]["code"] == "INVALID_OTP"
    assert not TelegramAccount.objects.exists()


def test_staff_number_is_told_why_no_code_comes(admin_user):
    response = bot().post("/api/v1/bot/otp/request/", {"phone": admin_user.phone})
    assert response.status_code == 403 and response.json()["error"]["code"] == "WRONG_APPLICATION"
    assert not InMemorySMSProvider.outbox


def test_failed_sms_is_reported_and_can_be_retried_at_once(monkeypatch):
    phone = {"phone": "+998901234567"}
    with monkeypatch.context() as m:
        m.setattr(InMemorySMSProvider, "send", lambda self, *a: SMSResult(ok=False, error="HTTP 400"))
        assert bot().post("/api/v1/bot/otp/request/", phone).json()["error"]["code"] == "SMS_NOT_SENT"
    assert SMSLog.objects.get().status == SMSLog.Status.FAILED
    assert bot().post("/api/v1/bot/otp/request/", phone).status_code == 200


def test_newest_verified_telegram_account_replaces_the_old_one(customer):
    link(customer, "customer", 1)
    link(customer, "customer", 2)
    assert list(TelegramAccount.objects.values_list("telegram_id", flat=True)) == [2]


def test_courier_bot_accepts_only_couriers_added_by_an_admin(customer, courier, admin_user):
    c = bot("courier", 700)
    refused = c.post("/api/v1/bot/otp/request/", {"phone": customer.phone})
    assert refused.json()["error"]["code"] == "COURIER_NOT_AUTHORIZED" and not InMemorySMSProvider.outbox
    assert c.post("/api/v1/bot/otp/verify/", {"phone": customer.phone, "code": "123456"}).status_code == 400
    assert c.post("/api/v1/bot/register/", {"registration_token": "x", "full_name": "Hacker"}).json()["error"]["code"] == "COURIER_NOT_AUTHORIZED"
    assert login(c, courier.phone).json()["data"]["status"] == "linked"
    assert c.get("/api/v1/courier/profile/").status_code == 200
    set_authorization(courier.courier_profile, False, admin_user)
    assert c.get("/api/v1/courier/profile/").status_code == 403


def test_bot_credentials_are_checked(customer):
    link(customer, "customer", 501)
    bad = APIClient()
    bad.credentials(HTTP_X_BOT_SECRET="wrong", HTTP_X_TELEGRAM_USER="501")
    assert bad.get("/api/v1/orders/").status_code == 401
    assert bad.get("/api/v1/bot/session/").status_code in (401, 403)
    assert APIClient().get("/api/v1/bot/session/").status_code in (401, 403)
    assert bot("courier", 501).get("/api/v1/orders/").status_code == 401  # links are separate per bot


def test_bot_secret_must_be_configured(customer, settings):
    settings.CUSTOMER_BOT_API_SECRET = ""
    link(customer, "customer", 501)
    assert APIClient().get("/api/v1/orders/", HTTP_X_BOT_SECRET="", HTTP_X_TELEGRAM_USER="501").status_code == 401


# --- Mini App login --------------------------------------------------------------

def init_data(telegram_id=501, token="111:customer-test-token", age=0) -> str:
    fields = {"auth_date": str(int(time.time()) - age), "query_id": "q", "user": json.dumps({"id": telegram_id, "first_name": "Ali"})}
    return urlencode(fields | {"hash": sign(fields, token)})


def test_init_data_signature_age_and_tampering():
    token = "111:customer-test-token"
    assert validate(init_data(), token, 60).id == 501
    for bad in (init_data(token="999:other"), init_data(age=120), init_data().replace("501", "502"), init_data() + "&auth_date=1", "", "hash=%C3%A9"):
        with pytest.raises(InvalidInitData):
            validate(bad, token, 60)
    with pytest.raises(InvalidInitData):
        validate(init_data(token=""), "", 60)


def test_mini_app_login(customer, api):
    url = "/api/v1/auth/telegram/"
    assert api.post(url, {"init_data": init_data()}).json()["error"]["code"] == "TELEGRAM_NOT_LINKED"
    link(customer, "customer", 501)
    data = api.post(url, {"init_data": init_data(), "device_id": "a"}).json()["data"]
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {data['access']}")
    assert api.get("/api/v1/customers/me/").json()["data"]["phone"] == customer.phone
    assert APIClient().post(url, {"init_data": "x=1"}).json()["error"]["code"] == "INVALID_INIT_DATA"
    customer.is_active = False
    customer.save()
    assert APIClient().post(url, {"init_data": init_data()}).json()["error"]["code"] == "ACCOUNT_SUSPENDED"


# --- notifications ---------------------------------------------------------------

def deliver(capture):
    with capture(execute=True):
        run_outbox()


def texts(kind="customer"):
    return [m.text for b, m in SENT if b == kind]


def test_customer_messages_through_the_whole_order(customer, address, product, courier, django_capture_on_commit_callbacks):
    capture = django_capture_on_commit_callbacks
    link(customer, "customer", 501)
    order = place_order(customer, address, product)
    deliver(capture)
    assert len(texts()) == 1 and "qabul qilindi" in texts()[0] and order.order_number in texts()[0]

    accept_offer(run_dispatch(order.id)[0].id, courier)
    deliver(capture)
    assert "Kuryer buyurtmangizni qabul qildi" in texts()[1] and courier.phone in texts()[1]

    c = client_for(courier)
    c.post(f"/api/v1/courier/orders/{order.id}/pickup/")
    c.post(f"/api/v1/courier/orders/{order.id}/start/")
    deliver(capture)
    assert len(texts()) == 3 and "yo'lda" in texts()[2] and courier.full_name in texts()[2]


def test_click_order_messages(customer, address, product, sys_settings, django_capture_on_commit_callbacks):
    link(customer, "customer", 501)
    order = place_order(customer, address, product, method="CLICK")
    deliver(django_capture_on_commit_callbacks)
    assert "To'lov kutilmoqda" in texts()[0]
    pay_with_click(order.payments.get())
    deliver(django_capture_on_commit_callbacks)
    assert len(texts()) == 2 and "To'lov muvaffaqiyatli" in texts()[1] and "20 000 UZS" in texts()[1]


def _notification(customer):
    link(customer, "customer", 501)
    return Notification.objects.create(user=customer, type="broadcast", title="<b>Aksiya", body="19L & chegirma")


def test_notification_is_sent_once_and_escaped(customer):
    n = _notification(customer)
    for _ in range(3):
        send_telegram_notification(str(n.id))
    assert texts() == ["<b>&lt;b&gt;Aksiya</b>\n\n19L &amp; chegirma"]


def test_temporary_telegram_error_is_retried(customer):
    n = _notification(customer)
    InMemoryTelegramClient.FAIL_WITH.append(TelegramRetry("flood", 0))
    send_telegram_notification.apply(args=[str(n.id)], throw=False)
    assert len(texts()) == 1 and TelegramDelivery.objects.get().status == "SENT"


def test_blocked_bot_stops_messages_until_the_user_returns(customer):
    n = _notification(customer)
    InMemoryTelegramClient.FAIL_WITH.append(TelegramBlocked("bot was blocked by the user"))
    send_telegram_notification(str(n.id))
    assert TelegramAccount.objects.get().is_blocked and TelegramDelivery.objects.get().status == "SKIPPED"
    bot().get("/api/v1/bot/session/")
    assert not TelegramAccount.objects.get().is_blocked


def test_offer_reaches_the_courier_and_closes(customer, address, product, courier, admin_user, django_capture_on_commit_callbacks):
    from apps.dispatch.models import DispatchOffer

    second = make_courier(admin_user, "+998971000002", location=(41.3161, 69.2861))
    link(courier, "courier", 701)
    link(second, "courier", 702)
    order = place_order(customer, address, product)
    with django_capture_on_commit_callbacks(execute=True):
        offers = run_dispatch(order.id)
    assert len(texts("courier")) == 2 and order.order_number in texts("courier")[0]
    markup = SENT[0][1].reply_markup["inline_keyboard"][0]
    assert all(len(b["callback_data"].encode()) <= 64 for b in markup)
    mine = next(o for o in offers if o.courier_id == courier.pk)
    with django_capture_on_commit_callbacks(execute=True), transaction.atomic():
        accept_offer(mine.id, courier)
    assert [(chat, "boshqa kuryerga" in text) for _, chat, _, text in InMemoryTelegramClient.EDITED] == [(702, True)]
    DispatchOffer.objects.update(status="PENDING", expires_at="2020-01-01T00:00:00Z")
    assert expire_offers() == 2


def test_courier_hears_about_orders_he_lost_and_reviewed_proofs(customer, address, product, courier, admin_user, django_capture_on_commit_callbacks):
    capture = django_capture_on_commit_callbacks
    second = make_courier(admin_user, "+998971000002", location=(41.3161, 69.2861))
    link(courier, "courier", 701)
    order = place_order(customer, address, product)
    accept_offer(run_dispatch(order.id)[0].id, courier)
    SENT.clear()
    with capture(execute=True):
        admin_assign(order.id, second.pk, admin_user)
    assert "boshqa kuryerga berildi" in SENT[0][1].text and order.order_number in SENT[0][1].text
    with capture(execute=True):
        admin_assign(order.id, courier.pk, admin_user)
    SENT.clear()
    with capture(execute=True):
        cancel_order(order.id, admin_user, "Mijoz so'radi")
    assert "bekor qilindi" in texts("courier")[0]
    [[button]] = SENT[0][1].reply_markup["inline_keyboard"]
    assert button["web_app"]["url"] == "https://app.example.uz/courier/"
    assert list(courier.notifications.values_list("type", flat=True))[:1] == ["courier.order_cancelled"]


@pytest.mark.parametrize(("approve", "text"), [(True, "Yetkazish tasdiqlandi"), (False, "qayta yuboring. Izoh: Rasm xira")])
def test_courier_is_told_the_result_of_a_review(customer, address, product, courier, admin_user, django_capture_on_commit_callbacks, approve, text):
    link(courier, "courier", 701)
    order = place_order(customer, address, product)
    accept_offer(run_dispatch(order.id)[0].id, courier)
    c = client_for(courier)
    for step in ("pickup", "start"):
        c.post(f"/api/v1/courier/orders/{order.id}/{step}/")
    c.post(f"/api/v1/courier/orders/{order.id}/cash-collected/", {"amount": str(order.total_amount)}, format="json")
    point = make_point(41.40, 69.40)
    proof = DeliveryProof.objects.create(
        order=order, courier=courier, captured_location=point, captured_at=timezone.now(), distance_m=9000, result="CRITICAL", review_status="PENDING",
    )
    SENT.clear()
    with django_capture_on_commit_callbacks(execute=True):
        review_proof(proof.id, admin_user, approve, "" if approve else "Rasm xira")
    assert text in texts("courier")[0]
    assert SENT[0][1].reply_markup["inline_keyboard"][0][0]["web_app"]["url"].endswith(f"/courier/orders/{order.id}")


# --- rating ------------------------------------------------------------------------

def test_rating_only_after_delivery_and_only_by_the_owner(customer, other_customer, address, product, courier):
    from apps.delivery.services import _finish_delivery
    from apps.orders.models import Order

    link(customer, "customer", 501)
    link(other_customer, "customer", 502)
    order = place_order(customer, address, product)
    url = f"/api/v1/orders/{order.id}/rating/"
    assert bot().post(url, {"stars": 5}).json()["error"]["code"] == "ORDER_NOT_DELIVERED"
    Order.objects.filter(pk=order.pk).update(status="ON_THE_WAY", courier=courier)
    order.refresh_from_db()
    _finish_delivery(order, courier, "")
    assert bot(telegram_id=502).post(url, {"stars": 1}).status_code == 404
    assert bot().post(url, {"stars": 6}).status_code == 400
    assert bot().post(url, {"stars": 4}).status_code == 200
    bot().post(url, {"stars": 5, "comment": "Rahmat"})
    data = bot().get(f"/api/v1/orders/{order.id}/").json()["data"]
    assert data["rating"] == {"stars": 5, "comment": "Rahmat"} and "phone" not in data["courier"]
    courier.courier_profile.refresh_from_db()
    assert courier.courier_profile.rating == 5
