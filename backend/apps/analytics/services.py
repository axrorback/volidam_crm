"""Aggregate analytics. Everything is computed in SQL (no loading of whole
tables into memory). Revenue = payments in PAID state by ``paid_at``;
refunded payments are excluded and reported separately."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import Coalesce, TruncDay, TruncMonth, TruncWeek
from django.utils import timezone
from django.utils.dateparse import parse_date

from apps.accounts.models import Role, User
from apps.common.models import SystemSettings
from apps.couriers.models import CourierProfile, CourierShift
from apps.inventory.models import Stock, StockMovement
from apps.orders.models import FINAL_STATUSES, Order, OrderItem, OrderStatus, PaymentMethod, PaymentStatus
from apps.payments.models import Payment

ZERO = Decimal("0")


@dataclass
class DateRange:
    start: datetime
    end: datetime
    label: str

    def as_dict(self) -> dict:
        return {"from": self.start.isoformat(), "to": self.end.isoformat(), "preset": self.label}


def parse_range(params) -> DateRange:
    tz = timezone.get_current_timezone()
    today = timezone.localdate()
    preset = params.get("preset", "today")

    def at(d):
        return timezone.make_aware(datetime.combine(d, datetime.min.time()), tz)

    if preset == "yesterday":
        return DateRange(at(today - timedelta(days=1)), at(today), preset)
    if preset == "7d":
        return DateRange(at(today - timedelta(days=6)), at(today + timedelta(days=1)), preset)
    if preset == "30d":
        return DateRange(at(today - timedelta(days=29)), at(today + timedelta(days=1)), preset)
    if preset == "custom":
        df = parse_date(params.get("date_from", "") or "") or today
        dt = parse_date(params.get("date_to", "") or "") or today
        if dt < df:
            df, dt = dt, df
        dt = min(dt, df + timedelta(days=366))
        return DateRange(at(df), at(dt + timedelta(days=1)), preset)
    return DateRange(at(today), at(today + timedelta(days=1)), "today")


def _paid(r: DateRange):
    return Payment.objects.filter(status=PaymentStatus.PAID, paid_at__gte=r.start, paid_at__lt=r.end)


def overview(r: DateRange) -> dict:
    orders = Order.objects.filter(created_at__gte=r.start, created_at__lt=r.end)
    o = orders.aggregate(
        total=Count("id"),
        completed=Count("id", filter=Q(status=OrderStatus.DELIVERED)),
        cancelled=Count("id", filter=Q(status=OrderStatus.CANCELLED)),
        failed=Count("id", filter=Q(status__in=[OrderStatus.FAILED_DELIVERY, OrderStatus.RETURNED])),
    )
    pay = _paid(r).aggregate(
        total=Coalesce(Sum("amount"), ZERO),
        click=Coalesce(Sum("amount", filter=Q(method=PaymentMethod.CLICK)), ZERO),
        cash=Coalesce(Sum("amount", filter=Q(method=PaymentMethod.CASH)), ZERO),
    )
    refunded = Payment.objects.filter(status=PaymentStatus.REFUNDED, refunded_at__gte=r.start, refunded_at__lt=r.end).aggregate(v=Coalesce(Sum("refund_amount"), ZERO))["v"]
    duration = Order.objects.filter(status=OrderStatus.DELIVERED, delivered_at__gte=r.start, delivered_at__lt=r.end).aggregate(
        avg=Avg(ExpressionWrapper(F("delivered_at") - F("created_at"), output_field=DurationField()))
    )["avg"]
    threshold = SystemSettings.load().default_low_stock_threshold
    low_stock = Stock.objects.filter(warehouse__is_active=True).annotate(avail=F("quantity") - F("reserved")).filter(
        Q(low_stock_threshold__isnull=True, avail__lte=threshold) | Q(low_stock_threshold__isnull=False, avail__lte=F("low_stock_threshold"))
    ).count()
    return {
        "range": r.as_dict(),
        "total_customers": User.objects.filter(role=Role.CUSTOMER).count(),
        "new_customers": User.objects.filter(role=Role.CUSTOMER, date_joined__gte=r.start, date_joined__lt=r.end).count(),
        "total_couriers": CourierProfile.objects.filter(is_authorized=True).count(),
        "online_couriers": CourierProfile.objects.filter(is_online=True, is_authorized=True).count(),
        "couriers_worked": CourierShift.objects.filter(started_at__lt=r.end).filter(Q(ended_at__isnull=True) | Q(ended_at__gte=r.start)).values("courier").distinct().count(),
        "orders": o["total"],
        "completed_orders": o["completed"],
        "cancelled_orders": o["cancelled"],
        "failed_orders": o["failed"],
        "pending_orders": Order.objects.exclude(status__in=FINAL_STATUSES).exclude(status=OrderStatus.FAILED_DELIVERY).count(),
        "active_deliveries": Order.objects.filter(status__in=[OrderStatus.ACCEPTED, OrderStatus.PICKED_UP, OrderStatus.ON_THE_WAY]).count(),
        "revenue": str(pay["total"]),
        "click_revenue": str(pay["click"]),
        "cash_revenue": str(pay["cash"]),
        "refunded": str(refunded),
        "average_delivery_seconds": int(duration.total_seconds()) if duration else None,
        "inventory_warnings": low_stock,
        "deliveries_pending_review": Order.objects.filter(delivery_review="PENDING").count(),
        "flagged_deliveries": Order.objects.filter(is_flagged=True, created_at__gte=r.start, created_at__lt=r.end).count(),
    }


TRUNC = {"day": TruncDay, "week": TruncWeek, "month": TruncMonth}


def sales(r: DateRange, granularity: str = "day") -> dict:
    trunc = TRUNC.get(granularity, TruncDay)
    series = (
        _paid(r).annotate(period=trunc("paid_at")).values("period")
        .annotate(revenue=Sum("amount"), orders=Count("order", distinct=True),
                  click=Coalesce(Sum("amount", filter=Q(method=PaymentMethod.CLICK)), ZERO),
                  cash=Coalesce(Sum("amount", filter=Q(method=PaymentMethod.CASH)), ZERO))
        .order_by("period")
    )
    totals = _paid(r).aggregate(revenue=Coalesce(Sum("amount"), ZERO), orders=Count("order", distinct=True))
    delivered_items = OrderItem.objects.filter(order__status=OrderStatus.DELIVERED, order__delivered_at__gte=r.start, order__delivered_at__lt=r.end)
    by_product = delivered_items.values("product_id", "product_name").annotate(quantity=Sum("quantity"), revenue=Sum("total_price")).order_by("-revenue")[:20]
    by_category = delivered_items.values(category=F("product__category__name")).annotate(quantity=Sum("quantity"), revenue=Sum("total_price")).order_by("-revenue")
    by_method = _paid(r).values("method").annotate(revenue=Sum("amount"), count=Count("id"))
    aov = (totals["revenue"] / totals["orders"]) if totals["orders"] else ZERO
    return {
        "range": r.as_dict(),
        "granularity": granularity,
        "total_revenue": str(totals["revenue"]),
        "order_count": totals["orders"],
        "average_order_value": str(round(aov, 2)),
        "series": [{"period": s["period"].date().isoformat(), "revenue": str(s["revenue"]), "orders": s["orders"], "click": str(s["click"]), "cash": str(s["cash"])} for s in series],
        "by_payment_method": [{"method": m["method"], "revenue": str(m["revenue"]), "count": m["count"]} for m in by_method],
        "by_product": [{"product_id": str(p["product_id"]) if p["product_id"] else None, "name": p["product_name"], "quantity": p["quantity"], "revenue": str(p["revenue"])} for p in by_product],
        "by_category": [{"category": c["category"] or "-", "quantity": c["quantity"], "revenue": str(c["revenue"])} for c in by_category],
    }


def couriers(r: DateRange) -> list[dict]:
    from apps.dispatch.models import DispatchOffer

    base = CourierProfile.objects.select_related("user")
    delivered = Q(user__courier_orders__status=OrderStatus.DELIVERED, user__courier_orders__delivered_at__gte=r.start, user__courier_orders__delivered_at__lt=r.end)
    rows = {
        p.id: {
            "courier_id": str(p.user_id), "full_name": p.user.full_name, "phone": p.user.phone, "is_online": p.is_online,
            "delivered": p.delivered, "cash_collected": "0",
            "failed": 0, "accepted": 0, "rejected": 0, "expired": 0, "working_seconds": 0,
            "average_delivery_seconds": int(p.avg_dur.total_seconds()) if p.avg_dur else None,
        }
        for p in base.annotate(
            delivered=Count("user__courier_orders", filter=delivered),
            avg_dur=Avg(ExpressionWrapper(F("user__courier_orders__delivered_at") - F("user__courier_orders__accepted_at"), output_field=DurationField()), filter=delivered),
        )
    }
    by_user = {v["courier_id"]: v for v in rows.values()}
    collected = Payment.objects.filter(
        is_active=True, collected_amount__isnull=False, order__status=OrderStatus.DELIVERED, order__delivered_at__gte=r.start, order__delivered_at__lt=r.end,
    )
    for c in collected.order_by().values("order__courier_id").annotate(v=Sum("collected_amount")):
        if str(c["order__courier_id"]) in by_user:
            by_user[str(c["order__courier_id"])]["cash_collected"] = str(c["v"])
    for f in Order.objects.filter(status__in=[OrderStatus.FAILED_DELIVERY, OrderStatus.RETURNED], updated_at__gte=r.start, updated_at__lt=r.end).values("courier_id").annotate(n=Count("id")):
        if str(f["courier_id"]) in by_user:
            by_user[str(f["courier_id"])]["failed"] = f["n"]
    for o in DispatchOffer.objects.filter(created_at__gte=r.start, created_at__lt=r.end).values("courier_id", "status").annotate(n=Count("id")):
        row = by_user.get(str(o["courier_id"]))
        if row and o["status"] in ("ACCEPTED", "REJECTED", "EXPIRED"):
            row[o["status"].lower()] = o["n"]
    now = timezone.now()
    for s in CourierShift.objects.filter(started_at__lt=r.end).filter(Q(ended_at__isnull=True) | Q(ended_at__gte=r.start)).values("courier_id", "started_at", "ended_at"):
        row = rows.get(s["courier_id"])
        if row:
            start = max(s["started_at"], r.start)
            end = min(s["ended_at"] or now, r.end)
            row["working_seconds"] += max(0, int((end - start).total_seconds()))
    result = sorted(rows.values(), key=lambda x: -x["delivered"])
    for row in result:
        offered = row["accepted"] + row["rejected"] + row["expired"]
        row["acceptance_rate"] = round(row["accepted"] / offered, 3) if offered else None
    return result


def customers(r: DateRange) -> dict:
    cust = User.objects.filter(role=Role.CUSTOMER)
    active_ids = Order.objects.filter(created_at__gte=r.start, created_at__lt=r.end).values("customer_id").distinct()
    returning = Order.objects.filter(customer_id__in=active_ids, created_at__lt=r.start).values("customer_id").distinct().count()
    delivered = Order.objects.filter(status=OrderStatus.DELIVERED)
    per_customer = delivered.values("customer_id").annotate(n=Count("id"), spent=Sum("total_amount"))
    agg = per_customer.aggregate(avg_orders=Avg("n"), avg_ltv=Avg("spent"))
    top = per_customer.order_by("-spent")[:10]
    names = dict(User.objects.filter(id__in=[t["customer_id"] for t in top]).values_list("id", "full_name"))
    return {
        "range": r.as_dict(),
        "total_customers": cust.count(),
        "new_customers": cust.filter(date_joined__gte=r.start, date_joined__lt=r.end).count(),
        "active_customers": active_ids.count(),
        "returning_customers": returning,
        "average_orders_per_customer": round(float(agg["avg_orders"] or 0), 2),
        "average_lifetime_value": str(round(agg["avg_ltv"] or ZERO, 2)),
        "top_customers": [{"customer_id": str(t["customer_id"]), "full_name": names.get(t["customer_id"], ""), "orders": t["n"], "spent": str(t["spent"])} for t in top],
    }


def inventory(r: DateRange) -> dict:
    threshold = SystemSettings.load().default_low_stock_threshold
    stock = Stock.objects.filter(warehouse__is_active=True).values("product_id", "product__name").annotate(
        quantity=Sum("quantity"), reserved=Sum("reserved")
    ).order_by("product__name")
    movements = StockMovement.objects.filter(created_at__gte=r.start, created_at__lt=r.end).values("movement_type").annotate(
        count=Count("id"), quantity=Sum("quantity_delta")
    )
    best = OrderItem.objects.filter(order__status=OrderStatus.DELIVERED, order__delivered_at__gte=r.start, order__delivered_at__lt=r.end).values("product_name").annotate(qty=Sum("quantity")).order_by("-qty")[:10]
    warehouses = Order.objects.filter(created_at__gte=r.start, created_at__lt=r.end, warehouse__isnull=False).values("warehouse__name").annotate(
        orders=Count("id"), delivered=Count("id", filter=Q(status=OrderStatus.DELIVERED))
    )
    low = Stock.objects.filter(warehouse__is_active=True).annotate(avail=F("quantity") - F("reserved")).filter(
        Q(low_stock_threshold__isnull=True, avail__lte=threshold) | Q(low_stock_threshold__isnull=False, avail__lte=F("low_stock_threshold"))
    ).select_related("product", "warehouse")
    return {
        "range": r.as_dict(),
        "stock": [{"product_id": str(s["product_id"]), "name": s["product__name"], "quantity": s["quantity"], "reserved": s["reserved"], "available": s["quantity"] - s["reserved"]} for s in stock],
        "movements": list(movements),
        "best_sellers": list(best),
        "low_stock": [{"stock_id": str(s.id), "product": s.product.name, "warehouse": s.warehouse.name, "available": s.avail} for s in low],
        "warehouses": [{"warehouse": w["warehouse__name"], "orders": w["orders"], "delivered": w["delivered"]} for w in warehouses],
    }
