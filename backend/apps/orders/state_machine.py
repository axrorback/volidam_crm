"""Central definition of allowed order status transitions."""

from __future__ import annotations

from apps.common.exceptions import Conflict

from .models import OrderStatus as S

TRANSITIONS: dict[str, frozenset[str]] = {
    S.PENDING_PAYMENT: frozenset({S.CONFIRMED, S.CANCELLED}),
    S.CONFIRMED: frozenset({S.PREPARING, S.READY_FOR_DISPATCH, S.CANCELLED}),
    S.PREPARING: frozenset({S.READY_FOR_DISPATCH, S.CANCELLED}),
    S.READY_FOR_DISPATCH: frozenset({S.ASSIGNED, S.ACCEPTED, S.PREPARING, S.CANCELLED}),
    S.ASSIGNED: frozenset({S.ACCEPTED, S.READY_FOR_DISPATCH, S.CANCELLED}),
    S.ACCEPTED: frozenset({S.PICKED_UP, S.READY_FOR_DISPATCH, S.CANCELLED}),
    S.PICKED_UP: frozenset({S.ON_THE_WAY, S.FAILED_DELIVERY}),
    S.ON_THE_WAY: frozenset({S.DELIVERED, S.FAILED_DELIVERY}),
    S.FAILED_DELIVERY: frozenset({S.RETURNED}),
    S.DELIVERED: frozenset(),
    S.CANCELLED: frozenset(),
    S.RETURNED: frozenset(),
}

CUSTOMER_CANCELLABLE = frozenset({S.PENDING_PAYMENT, S.CONFIRMED, S.PREPARING, S.READY_FOR_DISPATCH, S.ASSIGNED})
ADMIN_CANCELLABLE = frozenset({S.PENDING_PAYMENT, S.CONFIRMED, S.PREPARING, S.READY_FOR_DISPATCH, S.ASSIGNED, S.ACCEPTED})


class InvalidTransition(Conflict):
    code = "INVALID_STATUS_TRANSITION"


def can_transition(current: str, new: str) -> bool:
    return new in TRANSITIONS.get(current, frozenset())


def assert_transition(current: str, new: str) -> None:
    if not can_transition(current, new):
        raise InvalidTransition(f"Order cannot move from {current} to {new}.", details={"from": current, "to": new})
