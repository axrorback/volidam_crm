"""Strict schema of the events on the ``payment.click`` topic."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

EVENT_PAID = "payment.paid"
PROVIDER_CLICK = "click"
STATUS_PAID = "PAID"
REQUIRED = ("event", "provider", "order_id", "order_account", "amount_uzs", "order_status", "paid_at")
_NAMESPACE = uuid.UUID("5f0d5f0e-6c0b-4c38-9a53-0a5f6d0c1c11")


class InvalidPaymentEvent(ValueError):
    """The message can never be processed. Retrying does not help."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class PaymentPaidEvent:
    """``order_id`` is the Click API's own id. ``order_account`` is the id we sent: the Volidam order UUID."""

    order_id: str
    order_account: str
    amount_uzs: Decimal
    paid_at: datetime

    @property
    def event_id(self) -> uuid.UUID:
        """The schema has no event id, so derive a stable one: one paid event per external order."""
        return uuid.uuid5(_NAMESPACE, f"{PROVIDER_CLICK}:{EVENT_PAID}:{self.order_id.lower()}")


def decode(raw: bytes | str | None) -> dict:
    try:
        data = json.loads(raw or b"")
    except (ValueError, UnicodeDecodeError) as exc:
        raise InvalidPaymentEvent("INVALID_JSON", "Message is not valid JSON.") from exc
    if not isinstance(data, dict):
        raise InvalidPaymentEvent("INVALID_SCHEMA", "Message must be a JSON object.")
    return data


def parse(data: dict) -> PaymentPaidEvent:
    missing = [f for f in REQUIRED if f not in data]
    if missing:
        raise InvalidPaymentEvent("INVALID_SCHEMA", f"Missing fields: {', '.join(missing)}")
    wrong = [f for f in REQUIRED if f != "amount_uzs" and not isinstance(data[f], str)]
    if wrong:
        raise InvalidPaymentEvent("INVALID_SCHEMA", f"Fields must be strings: {', '.join(wrong)}")
    if data["provider"] != PROVIDER_CLICK:
        raise InvalidPaymentEvent("UNSUPPORTED_PROVIDER", f"Unsupported provider: {data['provider']!r}")
    if data["event"] != EVENT_PAID:
        raise InvalidPaymentEvent("UNSUPPORTED_EVENT", f"Unsupported event: {data['event']!r}")
    if data["order_status"].upper() != STATUS_PAID:  # the Click API really sends "paid"
        raise InvalidPaymentEvent("STATUS_MISMATCH", f"order_status is {data['order_status']!r}, expected 'PAID'")
    order_id = data["order_id"].strip()
    if not order_id or len(order_id) > 64:
        raise InvalidPaymentEvent("INVALID_SCHEMA", "order_id must be 1 to 64 characters.")
    return PaymentPaidEvent(
        order_id=order_id, order_account=data["order_account"], amount_uzs=_amount(data["amount_uzs"]), paid_at=_timestamp(data["paid_at"]),
    )


def _amount(value) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise InvalidPaymentEvent("INVALID_AMOUNT", "amount_uzs must be a decimal string.")
    try:
        amount = Decimal(value)
    except InvalidOperation as exc:
        raise InvalidPaymentEvent("INVALID_AMOUNT", "amount_uzs is not a number.") from exc
    if not amount.is_finite() or amount <= 0:
        raise InvalidPaymentEvent("INVALID_AMOUNT", "amount_uzs must be positive.")
    return amount


def _timestamp(value: str) -> datetime:
    try:
        ts = datetime.fromisoformat(value)
    except ValueError as exc:
        raise InvalidPaymentEvent("INVALID_SCHEMA", "paid_at is not an ISO 8601 timestamp.") from exc
    if ts.tzinfo is None:
        raise InvalidPaymentEvent("INVALID_SCHEMA", "paid_at must include a UTC offset.")
    return ts
