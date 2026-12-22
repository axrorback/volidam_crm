"""Nearby-courier dispatch engine with neighbourhood batching."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal

from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.measure import D
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.common.models import SystemSettings
from apps.couriers.models import CourierProfile
from apps.orders.models import ACTIVE_COURIER_STATUSES, Order, OrderStatus

from . import routing
from .models import DispatchOffer, DispatchOfferOrder

logger = logging.getLogger(__name__)


@dataclass
class Candidate:
    profile: CourierProfile
    distance_m: float
    active_orders: int
    free_capacity: float
    score: float


@dataclass
class BatchPlan:
    orders: list[Order]
    sequence: list[int]
    route_km: float
    extra_minutes: float
    volume: float
    reasons: list[str] = field(default_factory=list)


def _excluded_couriers(order: Order) -> set:
    return set(
        DispatchOffer.objects.filter(offer_orders__order=order)
        .filter(Q(status__in=[DispatchOffer.Status.PENDING, DispatchOffer.Status.REJECTED, DispatchOffer.Status.EXPIRED]))
        .filter(created_at__gte=timezone.now() - timedelta(minutes=10))
        .values_list("courier_id", flat=True)
    )


def find_candidates(order: Order, s: SystemSettings) -> tuple[list[Candidate], float | None]:
    fresh = timezone.now() - timedelta(seconds=s.courier_location_stale_seconds)
    excluded = _excluded_couriers(order)
    volume = float(order.total_volume_liters)
    active_q = Q(user__courier_orders__status__in=ACTIVE_COURIER_STATUSES)
    for radius in s.dispatch_radii_km:
        qs = (
            CourierProfile.objects.filter(
                is_online=True, is_authorized=True, user__is_active=True, last_location__isnull=False,
                last_location_at__gte=fresh, last_location__dwithin=(order.delivery_location, D(km=radius)),
            )
            .exclude(user_id__in=excluded)
            .annotate(
                dist=Distance("last_location", order.delivery_location),
                active_orders=Count("user__courier_orders", filter=active_q),
                active_volume=Sum("user__courier_orders__total_volume_liters", filter=active_q),
            )
            .select_related("user")
        )
        result = []
        for p in qs:
            capacity = p.vehicle_capacity_liters or s.courier_default_capacity_liters
            max_orders = p.max_active_orders or s.courier_max_active_orders
            free = capacity - float(p.active_volume or 0)
            if p.active_orders >= max_orders or free < volume:
                continue
            dist_m = p.dist.m
            score = s.score_weight_distance * (dist_m / 1000.0) + s.score_weight_workload * p.active_orders
            result.append(Candidate(p, dist_m, p.active_orders, free, score))
        if result:
            result.sort(key=lambda c: c.score)
            return result, radius
    return [], None


def _latlng(point) -> tuple[float, float]:
    return (point.y, point.x)


def plan_batch(order: Order, candidate: Candidate, s: SystemSettings) -> BatchPlan | None:
    """Greedy batch builder. Adds compatible nearby READY orders while every
    configured constraint (distance, capacity, extra time, direction, size)
    still holds. Returns None when no companion order fits."""
    if not s.batching_enabled:
        return None
    companions = list(
        Order.objects.filter(
            status=OrderStatus.READY_FOR_DISPATCH, courier__isnull=True, warehouse_id=order.warehouse_id,
            delivery_location__dwithin=(order.delivery_location, D(km=s.batch_max_point_distance_km)),
        )
        .exclude(pk=order.pk)
        .exclude(offer_links__offer__status=DispatchOffer.Status.PENDING, offer_links__offer__is_batch=True)
        .annotate(d=Distance("delivery_location", order.delivery_location))
        .order_by("d")[: s.batch_max_size * 3]
    )
    if not companions:
        return None
    start = _latlng(candidate.profile.last_location)
    wh = order.warehouse
    via = _latlng(wh.location) if wh and wh.requires_pickup else None
    origin = via or start
    _, base_km = routing.plan(start, via, [_latlng(order.delivery_location)])

    batch = [order]
    volume = float(order.total_volume_liters)
    best: BatchPlan | None = None
    for comp in companions:
        if len(batch) >= s.batch_max_size:
            break
        new_volume = volume + float(comp.total_volume_liters)
        if new_volume > candidate.free_capacity:
            continue
        trial = batch + [comp]
        stops = [_latlng(o.delivery_location) for o in trial]
        if routing.max_bearing_deviation(origin, stops) > s.batch_max_bearing_deviation_deg:
            continue
        seq, km = routing.plan(start, via, stops)
        extra_minutes = (km - base_km) / max(s.batch_average_speed_kmh, 1) * 60
        if extra_minutes > s.batch_max_additional_minutes:
            continue
        batch, volume = trial, new_volume
        best = BatchPlan(orders=list(batch), sequence=seq, route_km=km, extra_minutes=extra_minutes, volume=volume)
    return best


def _create_offer(courier_user, orders: list[Order], *, sequence: list[int] | None, candidate: Candidate, radius, ttl, route_km=None, minutes=None) -> DispatchOffer:
    offer = DispatchOffer.objects.create(
        courier=courier_user, is_batch=len(orders) > 1, score=candidate.score, distance_m=candidate.distance_m,
        route_km=route_km, estimated_minutes=minutes, radius_km=radius, expires_at=timezone.now() + timedelta(seconds=ttl),
    )
    seq = sequence or list(range(len(orders)))
    DispatchOfferOrder.objects.bulk_create(
        [DispatchOfferOrder(offer=offer, order=orders[i], sequence=pos) for pos, i in enumerate(seq)]
    )
    return offer


def run_dispatch(order_id) -> list[DispatchOffer]:
    """Create offers for one READY order. Safe to call repeatedly."""
    from .services import publish_offer

    s = SystemSettings.load()
    with transaction.atomic():
        order = Order.objects.select_for_update(skip_locked=True, of=("self",)).select_related("warehouse").filter(pk=order_id).first()
        if order is None or order.status != OrderStatus.READY_FOR_DISPATCH or order.courier_id:
            return []
        if DispatchOffer.objects.filter(offer_orders__order=order, status=DispatchOffer.Status.PENDING).exists():
            return []
        order.dispatch_attempts += 1
        order.last_dispatch_at = timezone.now()
        order.save(update_fields=["dispatch_attempts", "last_dispatch_at", "updated_at"])

        candidates, radius = find_candidates(order, s)
        if not candidates:
            if order.no_courier_alerted_at is None:
                order.no_courier_alerted_at = timezone.now()
                order.save(update_fields=["no_courier_alerted_at"])
                transaction.on_commit(lambda: _alert_no_courier(order.id, order.order_number))
            return []

        offers: list[DispatchOffer] = []
        speed = max(s.batch_average_speed_kmh, 1)
        for idx, cand in enumerate(candidates[: s.offer_fanout]):
            plan = plan_batch(order, cand, s) if idx == 0 else None
            if plan:
                offer = _create_offer(
                    cand.profile.user, plan.orders, sequence=plan.sequence, candidate=cand, radius=radius,
                    ttl=s.offer_ttl_seconds, route_km=round(plan.route_km, 2), minutes=round(plan.route_km / speed * 60, 1),
                )
            else:
                start = _latlng(cand.profile.last_location)
                via = _latlng(order.warehouse.location) if order.warehouse and order.warehouse.requires_pickup else None
                _, km = routing.plan(start, via, [_latlng(order.delivery_location)])
                offer = _create_offer(
                    cand.profile.user, [order], sequence=None, candidate=cand, radius=radius, ttl=s.offer_ttl_seconds,
                    route_km=round(km, 2), minutes=round(km / speed * 60, 1),
                )
            offers.append(offer)
            transaction.on_commit(lambda o=offer: publish_offer(o.id))
    logger.info("Dispatch offers created", extra={"order_number": order.order_number, "offers": len(offers), "radius_km": radius})
    return offers


def _alert_no_courier(order_id, order_number) -> None:
    from apps.notifications.services import notify_admins

    notify_admins(
        "Kuryer topilmadi", f"{order_number} buyurtmasi uchun yaqin atrofda bo'sh kuryer yo'q.",
        type_="order.no_courier", data={"order_id": str(order_id)},
    )


ZERO = Decimal("0")
