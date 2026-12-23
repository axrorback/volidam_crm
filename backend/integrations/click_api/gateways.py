"""Available adapters, selected with ``CLICK_GATEWAY``."""

from __future__ import annotations

import requests
from django.conf import settings

from .base import (
    ClickPaymentGateway,
    GatewayError,
    GatewayNotConfigured,
    GatewayUnavailable,
    PaymentRequest,
    PaymentSession,
)

TIMEOUT_SECONDS = (5, 15)  # connect, read


class UnconfiguredClickGateway(ClickPaymentGateway):
    """Default. Hides Click from customers instead of failing at checkout."""

    is_available = False

    def create_payment(self, request: PaymentRequest) -> PaymentSession:
        raise GatewayNotConfigured("Click is not configured.")


class HttpClickGateway(ClickPaymentGateway):
    """The owner's Click API.

    ``POST CLICK_API_CREATE_URL`` with ``amount``, ``return_url`` and
    ``external_service_id``; no authentication. Answers 201 with
    ``{"success": true, "payment_link": "https://..."}``. The answer holds no
    id, so the payment is recognised later by ``external_service_id``, which
    comes back as ``order_account`` in the ``payment.click`` event.
    """

    @property
    def is_available(self) -> bool:
        return bool(settings.CLICK_API_CREATE_URL)

    def create_payment(self, request: PaymentRequest) -> PaymentSession:
        if not self.is_available:
            raise GatewayNotConfigured("CLICK_API_CREATE_URL is empty.")
        try:
            response = requests.post(
                settings.CLICK_API_CREATE_URL, json=request.as_payload(), timeout=TIMEOUT_SECONDS, allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise GatewayUnavailable(f"Click API request failed: {type(exc).__name__}") from exc
        if response.status_code != 201:
            error = GatewayUnavailable if response.status_code >= 500 else GatewayError
            raise error(f"Click API answered HTTP {response.status_code}")
        try:
            data = response.json()
        except ValueError as exc:
            raise GatewayError("Click API did not answer with JSON.") from exc
        link = data.get("payment_link") if isinstance(data, dict) and data.get("success") is True else None
        if not isinstance(link, str) or not link.startswith("https://"):
            raise GatewayError("Click API answered without a payment link.")
        return PaymentSession(payment_url=link, raw=data)


class StubClickGateway(ClickPaymentGateway):
    """For tests and local development only. No money moves; ``config.settings.prod`` rejects it."""

    requests: list[PaymentRequest] = []
    fail_next: bool = False

    def create_payment(self, request: PaymentRequest) -> PaymentSession:
        if StubClickGateway.fail_next:
            StubClickGateway.fail_next = False
            raise GatewayUnavailable("stub failure")
        StubClickGateway.requests.append(request)
        link = f"https://click.invalid/pay/{request.external_service_id}"
        return PaymentSession(payment_url=link, raw={"success": True, "payment_link": link})

    @classmethod
    def reset(cls) -> None:
        cls.requests.clear()
        cls.fail_next = False
