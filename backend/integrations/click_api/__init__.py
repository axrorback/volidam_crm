"""Adapter for the owner's existing Click payment API.

Volidam never talks to Click directly. It asks the external API to create a
payment through ``ClickPaymentGateway`` and learns the outcome only from the
``payment.click`` Kafka topic.
"""

from .base import (
    ClickPaymentGateway,
    GatewayError,
    GatewayNotConfigured,
    GatewayUnavailable,
    PaymentRequest,
    PaymentSession,
)
from .factory import get_gateway

__all__ = [
    "ClickPaymentGateway", "GatewayError", "GatewayNotConfigured", "GatewayUnavailable",
    "PaymentRequest", "PaymentSession", "get_gateway",
]
