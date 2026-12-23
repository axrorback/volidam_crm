"""Walks one cash order and one Click order through the running stack.

Runs inside the backend container, over HTTP, exactly like the bots and the Mini
App do. No Telegram, SMS or Click server is contacted: the Click gateway is the
stub, and "payment received" is an event we publish to payment.click ourselves.

    python smoke.py cash      registration -> cart -> order -> courier -> delivered -> rated
    python smoke.py click     Click order plus its payment event (sent twice)
    python smoke.py paid      waits until the consumer has marked that order as paid
"""

import base64
import hashlib
import hmac
import json
import os
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode

import requests

API = os.environ.get("SMOKE_API_URL", "http://127.0.0.1:8000/api/v1")
STATE = Path("/tmp/volidam-smoke.json")
CUSTOMER = {"telegram_id": 700001, "phone": "+998900000001"}
COURIER = {"telegram_id": 700002, "phone": "+998900000002"}
HOME = {"latitude": 41.3150, "longitude": 69.2850}
WAIT_SECONDS = 60
PIXEL = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def call(method: str, path: str, headers: dict, **kwargs):
    response = requests.request(method, API + path, headers=headers, timeout=20, **kwargs)
    body = response.json()
    if not response.ok:
        raise SystemExit(f"FAILED {method} {path}: {response.status_code} {body}")
    return body["data"]


def wait_for(what: str, check):
    deadline = time.time() + WAIT_SECONDS
    while time.time() < deadline:
        if result := check():
            print(f"ok   {what}")
            return result
        time.sleep(1)
    raise SystemExit(f"FAILED: timed out waiting for {what}")


def bot(kind: str, person: dict):
    headers = {"X-Bot-Secret": os.environ[f"{kind}_BOT_API_SECRET"], "X-Telegram-User": str(person["telegram_id"])}
    return lambda method, path, **kwargs: call(method, path, headers, **kwargs)


def sign_in(client, person: dict, name: str = "") -> None:
    if client("GET", "/bot/session/")["linked"]:
        return
    codes = dict(pair.split(":") for pair in os.environ["OTP_TEST_NUMBERS"].split(","))
    client("POST", "/bot/otp/request/", json={"phone": person["phone"]})
    result = client("POST", "/bot/otp/verify/", json={"phone": person["phone"], "code": codes[person["phone"]]})
    if result["status"] == "registration_required":
        client("POST", "/bot/register/", json={"registration_token": result["registration_token"], "full_name": name})


def init_data(person: dict) -> str:
    """Signs login data the way Telegram does for a Mini App."""
    fields = {"auth_date": str(int(time.time())), "user": json.dumps({"id": person["telegram_id"], "first_name": "Smoke"})}
    secret = hmac.new(b"WebAppData", os.environ["CUSTOMER_BOT_TOKEN"].encode(), hashlib.sha256).digest()
    text = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    return urlencode({**fields, "hash": hmac.new(secret, text.encode(), hashlib.sha256).hexdigest()})


def mini_app():
    sign_in(bot("CUSTOMER", CUSTOMER), CUSTOMER, "Smoke Mijoz")
    tokens = call("POST", "/auth/telegram/", {}, json={"init_data": init_data(CUSTOMER), "app": "customer", "device_id": "smoke"})
    headers = {"Authorization": f"Bearer {tokens['access']}"}
    return lambda method, path, extra=None, **kwargs: call(method, path, {**headers, **(extra or {})}, **kwargs)


def order(app, method: str) -> dict:
    addresses = app("GET", "/addresses/") or [app("POST", "/addresses/", json={"title": "HOME", "full_address": "Amir Temur 1", **HOME})]
    product = app("GET", "/catalog/products/")["results"][0]
    cart = app("PUT", f"/cart/products/{product['id']}/", json={"quantity": 2})
    assert cart["is_valid"], cart
    return app(
        "POST", "/orders/checkout/", {"Idempotency-Key": uuid.uuid4().hex},
        json={"address_id": addresses[0]["id"], "payment_method": method, "address_confirmed": True},
    )


def cash() -> None:
    app, courier = mini_app(), bot("COURIER", COURIER)
    sign_in(courier, COURIER)
    courier("POST", "/courier/online/")
    here = {**HOME, "accuracy": 5, "timestamp": datetime.now(UTC).isoformat()}
    courier("POST", "/courier/location/", json=here)

    created = order(app, "CASH")
    assert created["status"] in ("CONFIRMED", "READY_FOR_DISPATCH"), created["status"]
    print(f"ok   cash order {created['order_number']}")
    path = f"/courier/orders/{created['id']}"

    def offer():
        offers = courier("GET", "/courier/offers/")
        offers = offers["results"] if isinstance(offers, dict) else offers
        return next((o for o in offers if created["id"] in json.dumps(o)), None)

    courier("POST", f"/courier/offers/{wait_for('courier offer', offer)['offer_id']}/accept/")
    assert app("GET", f"/orders/{created['id']}/")["courier"]["phone"] == COURIER["phone"]
    courier("POST", f"{path}/pickup/")
    courier("POST", f"{path}/start/")
    owed = float(app("GET", "/customers/me/")["balance"])
    paid = float(created["total_amount"]) - 3000
    result = courier(
        "POST", f"{path}/complete/", files={"photo": ("proof.png", PIXEL, "image/png")},
        data={"cash_amount": paid, "note": "Smoke izoh", "capture_source": "telegram"},
    )
    assert result["order"]["status"] == "DELIVERED", result
    app("POST", f"/orders/{created['id']}/rating/", json={"stars": 5})
    final = app("GET", f"/orders/{created['id']}/")
    assert (final["status"], final["payment_status"], final["rating"]["stars"]) == ("DELIVERED", "PAID", 5)
    assert "phone" not in final["courier"], "the courier phone must disappear after delivery"
    assert float(app("GET", "/customers/me/")["balance"]) == owed - 3000, "the unpaid part must become a debt"
    print("ok   delivered, paid in cash with a debt, and rated")


def click() -> None:
    from confluent_kafka import Producer

    app = mini_app()
    created = order(app, "CLICK")
    assert created["status"] == "PENDING_PAYMENT", created["status"]
    event = {
        "event": "payment.paid", "provider": "click", "order_id": str(uuid.uuid4()),
        "order_account": created["id"], "amount_uzs": str(round(float(created["total_amount"]))), "order_status": "paid",
        "paid_at": datetime.now(UTC).isoformat(),
    }
    producer = Producer({"bootstrap.servers": os.environ["KAFKA_BOOTSTRAP_SERVERS"]})
    for _ in range(2):  # at-least-once delivery: the same event may arrive again
        producer.produce("payment.click", json.dumps(event).encode())
    assert producer.flush(20) == 0, "the event was not delivered to Kafka"
    STATE.write_text(json.dumps({"order": created["id"]}))
    time.sleep(3)
    status = app("GET", f"/orders/{created['id']}/")["payment_status"]
    print(f"ok   Click order {created['order_number']}, event sent twice, payment is {status}")
    if "--consumer-stopped" in sys.argv:
        assert status == "PENDING", "nothing but the consumer may mark an order as paid"


def paid() -> None:
    app, order_id = mini_app(), json.loads(STATE.read_text())["order"]

    def confirmed():
        current = app("GET", f"/orders/{order_id}/")
        return current if current["payment_status"] == "PAID" else None

    final = wait_for("payment event consumed", confirmed)
    assert [h["new_status"] for h in final["history"]].count("CONFIRMED") == 1, "the repeated event was applied twice"
    print("ok   paid once")


if __name__ == "__main__":
    {"cash": cash, "click": click, "paid": paid}[sys.argv[1]]()
