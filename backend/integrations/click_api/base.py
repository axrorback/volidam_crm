from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class PaymentRequest:
    """What Volidam knows when it asks for a payment."""

    amount: Decimal
    return_url: str
    external_service_id: str

    def as_payload(self) -> dict:
        """The three agreed fields: amount, return_url, external_service_id."""
        whole = self.amount == self.amount.to_integral_value()
        return {
            "amount": int(self.amount) if whole else float(self.amount),
            "return_url": self.return_url,
            "external_service_id": self.external_service_id,
        }


@dataclass(frozen=True, slots=True)
class PaymentSession:
    """What the external API returned for a created payment."""

    payment_url: str
    provider_order_id: str | None = None
    raw: dict = field(default_factory=dict)


class GatewayError(Exception):
    """The payment could not be created."""


class GatewayNotConfigured(GatewayError):
    """No adapter is configured, so Click must not be offered to customers."""


class GatewayUnavailable(GatewayError):
    """Temporary failure. The customer may try again."""


class ClickPaymentGateway(ABC):
    """Port implemented by every Click API adapter."""

    is_available: bool = True

    @abstractmethod
    def create_payment(self, request: PaymentRequest) -> PaymentSession:
        """Create a payment or raise ``GatewayError``."""
