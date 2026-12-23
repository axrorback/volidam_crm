"""Available adapters.

The HTTP adapter is deliberately missing: the owner has not supplied the API
contract yet (endpoint, authentication, response format). Once it arrives, add
an ``HttpClickGateway`` here and point ``CLICK_GATEWAY`` at it. Nothing else in
the codebase needs to change.
"""

from __future__ import annotations

import uuid

from .base import ClickPaymentGateway, GatewayNotConfigured, GatewayUnavailable, PaymentRequest, PaymentSession


class UnconfiguredClickGateway(ClickPaymentGateway):
    """Default. Hides Click from customers instead of failing at checkout."""

    is_available = False

    def create_payment(self, request: PaymentRequest) -> PaymentSession:
        raise GatewayNotConfigured("The Click API contract is not configured.")


class StubClickGateway(ClickPaymentGateway):
    """For tests and local development only. No money moves; ``config.settings.prod`` rejects it."""

    requests: list[PaymentRequest] = []
    fail_next: bool = False

    def create_payment(self, request: PaymentRequest) -> PaymentSession:
        if StubClickGateway.fail_next:
            StubClickGateway.fail_next = False
            raise GatewayUnavailable("stub failure")
        StubClickGateway.requests.append(request)
        order_id = str(uuid.uuid4())
        return PaymentSession(
            payment_url=f"https://click.invalid/pay/{order_id}", provider_order_id=order_id,
            raw={"stub": True, "order_id": order_id},
        )

    @classmethod
    def reset(cls) -> None:
        cls.requests.clear()
        cls.fail_next = False
