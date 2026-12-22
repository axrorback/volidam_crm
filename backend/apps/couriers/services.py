from __future__ import annotations

import logging
from datetime import datetime, timedelta

from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.common import realtime
from apps.common.exceptions import Conflict, ServiceError
from apps.common.geo import make_point
from apps.common.models import SystemSettings

from .models import CourierLocation, CourierProfile, CourierShift
from .selectors import location_cache_key

logger = logging.getLogger(__name__)


@transaction.atomic
def create_courier(*, full_name: str, phone: str, created_by, vehicle_type: str = "", vehicle_capacity_liters=None, max_active_orders=None) -> CourierProfile:
    """Admin-only courier registration. ``phone`` must already be normalized."""
    user = User.objects.select_for_update().filter(phone=phone).first()
    if user is not None:
        if user.role != Role.COURIER:
            raise Conflict("This phone number already belongs to another account.", "PHONE_IN_USE")
        if hasattr(user, "courier_profile"):
            raise Conflict("Courier already exists.", "COURIER_EXISTS")
    else:
        user = User.objects.create_user(phone=phone, full_name=full_name, role=Role.COURIER)
    return CourierProfile.objects.create(
        user=user, is_authorized=True, authorized_by=created_by, working_since=timezone.localdate(),
        vehicle_type=vehicle_type, vehicle_capacity_liters=vehicle_capacity_liters, max_active_orders=max_active_orders,
    )


def set_authorization(profile: CourierProfile, authorized: bool, actor) -> CourierProfile:
    from apps.authentication.services import revoke_sessions

    with transaction.atomic():
        profile.is_authorized = authorized
        profile.authorized_by = actor
        profile.save(update_fields=["is_authorized", "authorized_by", "updated_at"])
        if not authorized:
            if profile.is_online:
                go_offline(profile.user, reason="access_revoked")
            revoke_sessions(profile.user, reason="courier_revoked")
    return profile


def _open_shift(profile: CourierProfile) -> CourierShift | None:
    return CourierShift.objects.filter(courier=profile, ended_at__isnull=True).first()


def go_online(user) -> CourierProfile:
    with transaction.atomic():
        profile = CourierProfile.objects.select_for_update().get(user=user)
        if not profile.is_authorized or not user.is_active:
            raise ServiceError("Courier is not authorized.", "COURIER_NOT_AUTHORIZED", status_code=403)
        if not profile.is_online:
            profile.is_online = True
            profile.last_online_at = timezone.now()
            profile.save(update_fields=["is_online", "last_online_at", "updated_at"])
        if _open_shift(profile) is None:
            try:
                with transaction.atomic():
                    CourierShift.objects.create(courier=profile, started_at=timezone.now())
            except IntegrityError:
                pass
    realtime.send_on_commit(realtime.ADMIN_LIVE_GROUP, "courier.online", {"courier_id": str(user.id), "full_name": user.full_name})
    return profile


def go_offline(user, reason: str = "manual") -> CourierProfile:
    from apps.dispatch.services import courier_went_offline

    with transaction.atomic():
        profile = CourierProfile.objects.select_for_update().get(user=user)
        profile.is_online = False
        profile.save(update_fields=["is_online", "updated_at"])
        shift = _open_shift(profile)
        if shift:
            shift.ended_at = timezone.now()
            shift.end_reason = reason[:32]
            shift.save(update_fields=["ended_at", "end_reason", "updated_at"])
        courier_went_offline(user)
    cache.delete(location_cache_key(user.id))
    realtime.send_on_commit(realtime.ADMIN_LIVE_GROUP, "courier.offline", {"courier_id": str(user.id)})
    return profile


class LocationRejected(ServiceError):
    code = "LOCATION_REJECTED"


def record_location(user, *, latitude: float, longitude: float, accuracy: float | None = None,
                    speed: float | None = None, heading: float | None = None, timestamp: datetime | None = None) -> dict:
    """Validate + store a courier location update.

    The latest point goes to Redis (cheap, every update). The DB profile and
    history are written at most every ``location_persist_interval_seconds``.
    """
    s = SystemSettings.load()
    now = timezone.now()
    try:
        point = make_point(latitude, longitude)
    except ValueError as exc:
        raise LocationRejected("Invalid coordinates.") from exc
    if accuracy is not None and (accuracy < 0 or accuracy > s.location_max_accuracy_m):
        raise LocationRejected("GPS accuracy is too low.", "LOCATION_LOW_ACCURACY")
    ts = timestamp or now
    if timezone.is_naive(ts):
        ts = timezone.make_aware(ts)
    if ts > now + timedelta(seconds=30) or ts < now - timedelta(minutes=10):
        raise LocationRejected("Location timestamp is out of range.", "LOCATION_STALE")

    rate_key = f"courier:loc:rate:{user.id}"
    if not cache.add(rate_key, 1, s.location_min_interval_seconds):
        raise LocationRejected("Location updates are too frequent.", "LOCATION_RATE_LIMITED", status_code=429)

    profile = CourierProfile.objects.filter(user=user).only("id", "is_online", "is_authorized", "last_persisted_location_at").first()
    if profile is None or not profile.is_authorized:
        raise ServiceError("Courier is not authorized.", "COURIER_NOT_AUTHORIZED", status_code=403)
    if not profile.is_online:
        raise LocationRejected("Go online before sending location.", "COURIER_OFFLINE", status_code=409)

    data = {
        "courier_id": str(user.id), "latitude": point.y, "longitude": point.x, "accuracy": accuracy,
        "speed": speed, "heading": heading, "recorded_at": ts.isoformat(),
    }
    cache.set(location_cache_key(user.id), data, s.courier_location_stale_seconds * 2)

    update = {"last_location": point, "last_location_accuracy": accuracy, "last_location_at": ts, "inactive_alerted_at": None}
    persist = profile.last_persisted_location_at is None or (now - profile.last_persisted_location_at).total_seconds() >= s.location_persist_interval_seconds
    if persist:
        update["last_persisted_location_at"] = now
        CourierLocation.objects.create(
            courier_id=profile.id, shift=_open_shift(profile), location=point, accuracy=accuracy, speed=speed, heading=heading, recorded_at=ts
        )
    CourierProfile.objects.filter(pk=profile.pk).update(**update)

    realtime.send_now(realtime.ADMIN_LIVE_GROUP, "courier.location", data)
    from apps.orders.models import TRACKABLE_COURIER_STATUSES, Order

    for order_id in Order.objects.filter(courier=user, status__in=TRACKABLE_COURIER_STATUSES).values_list("id", flat=True):
        realtime.send_now(realtime.order_group(order_id), "courier.location", data)
    return data
