"""Click SHOP-API integration.

Implemented from the official docs:
  * Prepare / Complete callbacks: https://docs.click.uz/en/?p=15
  * Error codes:                  https://docs.click.uz/en/?p=9
  * Payment button / URL:         https://docs.click.uz/en/?p=101
  * Merchant API (reversal):      https://docs.click.uz/en/?p=161
"""

from __future__ import annotations

import hashlib
import hmac
import time
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

import requests
from django.conf import settings

# Supplier-side error codes (docs.click.uz ?p=9)
SUCCESS = 0
SIGN_CHECK_FAILED = -1
INCORRECT_AMOUNT = -2
ACTION_NOT_FOUND = -3
ALREADY_PAID = -4
USER_NOT_FOUND = -5
TRANSACTION_NOT_FOUND = -6
FAILED_TO_UPDATE = -7
BAD_REQUEST = -8
TRANSACTION_CANCELLED = -9

ERROR_NOTES = {
    SUCCESS: "Success",
    SIGN_CHECK_FAILED: "SIGN CHECK FAILED!",
    INCORRECT_AMOUNT: "Incorrect parameter amount",
    ACTION_NOT_FOUND: "Action not found",
    ALREADY_PAID: "Already paid",
    USER_NOT_FOUND: "User does not exist",
    TRANSACTION_NOT_FOUND: "Transaction does not exist",
    FAILED_TO_UPDATE: "Failed to update user",
    BAD_REQUEST: "Error in request from click",
    TRANSACTION_CANCELLED: "Transaction cancelled",
}

ACTION_PREPARE = 0
ACTION_COMPLETE = 1

PREPARE_FIELDS = ("click_trans_id", "service_id", "click_paydoc_id", "merchant_trans_id", "amount", "action", "error", "error_note", "sign_time", "sign_string")
COMPLETE_FIELDS = PREPARE_FIELDS + ("merchant_prepare_id",)


def prepare_sign(p: dict, secret: str | None = None) -> str:
    secret = settings.CLICK_SECRET_KEY if secret is None else secret
    raw = f"{p['click_trans_id']}{p['service_id']}{secret}{p['merchant_trans_id']}{p['amount']}{p['action']}{p['sign_time']}"
    return hashlib.md5(raw.encode()).hexdigest()


def complete_sign(p: dict, secret: str | None = None) -> str:
    secret = settings.CLICK_SECRET_KEY if secret is None else secret
    raw = (
        f"{p['click_trans_id']}{p['service_id']}{secret}{p['merchant_trans_id']}"
        f"{p['merchant_prepare_id']}{p['amount']}{p['action']}{p['sign_time']}"
    )
    return hashlib.md5(raw.encode()).hexdigest()


def verify_signature(p: dict, complete: bool) -> bool:
    expected = complete_sign(p) if complete else prepare_sign(p)
    return hmac.compare_digest(expected, str(p.get("sign_string", "")).lower())


def parse_amount(value) -> Decimal | None:
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def payment_url(*, merchant_trans_id: str, amount: Decimal, return_url: str | None = None) -> str:
    params = {
        "service_id": settings.CLICK_SERVICE_ID,
        "merchant_id": settings.CLICK_MERCHANT_ID,
        "amount": f"{amount:.2f}",
        "transaction_param": merchant_trans_id,
    }
    if settings.CLICK_MERCHANT_USER_ID:
        params["merchant_user_id"] = settings.CLICK_MERCHANT_USER_ID
    if return_url or settings.CLICK_RETURN_URL:
        params["return_url"] = return_url or settings.CLICK_RETURN_URL
    return f"{settings.CLICK_PAY_URL}?{urlencode(params)}"


def is_configured() -> bool:
    return all([settings.CLICK_SERVICE_ID, settings.CLICK_MERCHANT_ID, settings.CLICK_SECRET_KEY])


class ClickMerchantAPI:
    """Merchant API client. Auth header: ``merchant_user_id:sha1(timestamp + secret_key):timestamp``."""

    def __init__(self):
        self.base = settings.CLICK_MERCHANT_API_URL.rstrip("/")

    def _headers(self) -> dict:
        ts = str(int(time.time()))
        digest = hashlib.sha1(f"{ts}{settings.CLICK_SECRET_KEY}".encode()).hexdigest()
        return {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Auth": f"{settings.CLICK_MERCHANT_USER_ID}:{digest}:{ts}",
        }

    def reverse_payment(self, payment_id: str) -> dict:
        """Cancel (reverse) a completed payment. Verify the endpoint path with Click
        support for your merchant account before enabling in production."""
        resp = requests.delete(
            f"{self.base}/payment/reversal/{settings.CLICK_SERVICE_ID}/{payment_id}", headers=self._headers(), timeout=15
        )
        resp.raise_for_status()
        return resp.json()

    def status_by_merchant_trans_id(self, merchant_trans_id: str, date: str) -> dict:
        resp = requests.get(
            f"{self.base}/payment/status_by_mti/{settings.CLICK_SERVICE_ID}/{merchant_trans_id}/{date}",
            headers=self._headers(), timeout=15,
        )
        resp.raise_for_status()
        return resp.json()
