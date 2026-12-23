"""What a customer owes, or has paid in advance.

The balance is the sum of append-only entries: negative means debt, positive
means the customer paid more than needed. An order's price never changes; the
difference between the price and the cash taken at the door becomes an entry.
"""

from __future__ import annotations

from decimal import Decimal

from django.db.models import Count, DecimalField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce

from apps.common.exceptions import ServiceError

from .models import BalanceEntry, Payment

ZERO = Decimal("0.00")


def customer_balance(customer_id) -> Decimal:
    return BalanceEntry.objects.filter(customer_id=customer_id).aggregate(v=Sum("amount"))["v"] or ZERO


def balance_annotation(customer_ref: str = "pk") -> Coalesce:
    """The same balance as a queryset annotation. ``customer_ref`` points to the customer's id."""
    total = BalanceEntry.objects.filter(customer=OuterRef(customer_ref)).order_by().values("customer").annotate(v=Sum("amount")).values("v")
    return Coalesce(Subquery(total), Value(ZERO), output_field=DecimalField(max_digits=14, decimal_places=2))


def balance_summary() -> dict:
    totals = BalanceEntry.objects.order_by().values("customer").annotate(balance=Sum("amount")).aggregate(
        debt=Sum("balance", filter=Q(balance__lt=0)), credit=Sum("balance", filter=Q(balance__gt=0)),
        debtors=Count("customer", filter=Q(balance__lt=0)), creditors=Count("customer", filter=Q(balance__gt=0)),
    )
    return {
        "debt": str(-(totals["debt"] or ZERO)), "credit": str(totals["credit"] or ZERO),
        "debtors": totals["debtors"], "creditors": totals["creditors"],
    }


def cash_due(total: Decimal, balance: Decimal) -> Decimal:
    """Cash to ask for at the door: the order plus an old debt, or minus an old overpayment."""
    return max(ZERO, total - balance)


def record_order_cash(payment: Payment) -> None:
    """Called once the order is delivered. Cash taken for an undelivered order is refunded instead."""
    if payment.collected_amount is None or payment.collected_amount == payment.amount:
        return
    BalanceEntry.objects.get_or_create(
        order=payment.order, kind=BalanceEntry.Kind.ORDER,
        defaults={"customer_id": payment.order.customer_id, "amount": payment.collected_amount - payment.amount, "actor_id": payment.collected_by_id},
    )


def forgive_refunded_debt(payment: Payment, actor) -> None:
    """A refunded order is no longer owed for, so the part that was never paid is dropped."""
    shortfall = BalanceEntry.objects.filter(order=payment.order, kind=BalanceEntry.Kind.ORDER, amount__lt=0).first()
    if shortfall:
        BalanceEntry.objects.get_or_create(
            order=payment.order, kind=BalanceEntry.Kind.REFUND,
            defaults={"customer_id": shortfall.customer_id, "amount": -shortfall.amount, "actor": actor},
        )


def adjust_balance(customer, amount: Decimal, actor, comment: str = "") -> BalanceEntry:
    """Money that changed hands outside an order: positive when the customer paid, negative when we did."""
    if not amount:
        raise ServiceError("The amount must not be zero.", "INVALID_AMOUNT")
    return BalanceEntry.objects.create(customer=customer, kind=BalanceEntry.Kind.MANUAL, amount=amount, actor=actor, comment=comment)
