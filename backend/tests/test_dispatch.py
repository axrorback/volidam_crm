import threading
from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone

from apps.common.models import SystemSettings
from apps.couriers.models import CourierProfile, CourierShift
from apps.couriers.services import go_offline
from apps.dispatch.engine import run_dispatch
from apps.dispatch.models import DispatchOffer
from apps.dispatch.services import accept_offer, admin_assign, expire_offers, reject_offer
from apps.orders.models import Order, OrderStatus

from .conftest import FAR, HOME, NEAR_HOME, client_for, make_courier, place_order

pytestmark = pytest.mark.django_db


def test_online_offline_and_shift(courier):
    c = client_for(courier)
    data = c.get("/api/v1/courier/profile/").json()["data"]
    assert data["is_online"] and data["can_accept_orders"]
    assert CourierShift.objects.filter(courier__user=courier, ended_at__isnull=True).count() == 1
    data = c.post("/api/v1/courier/offline/").json()["data"]
    assert not data["is_online"]
    assert CourierShift.objects.get(courier__user=courier).ended_at is not None
    r = c.post("/api/v1/courier/location/", {"latitude": 41.3, "longitude": 69.2}, format="json")
    assert r.json()["error"]["code"] == "COURIER_OFFLINE"


def test_location_validation(courier):
    c = client_for(courier)
    assert c.post("/api/v1/courier/location/", {"latitude": 91, "longitude": 69}, format="json").status_code == 400
    r = c.post("/api/v1/courier/location/", {"latitude": 41.3, "longitude": 69.2, "accuracy": 5000}, format="json")
    assert r.json()["error"]["code"] == "LOCATION_LOW_ACCURACY"
    old = (timezone.now() - timedelta(hours=1)).isoformat()
    r = c.post("/api/v1/courier/location/", {"latitude": 41.3, "longitude": 69.2, "timestamp": old}, format="json")
    assert r.json()["error"]["code"] == "LOCATION_STALE"
    r = c.post("/api/v1/courier/location/", {"latitude": 41.3, "longitude": 69.2, "accuracy": 8}, format="json")
    assert r.status_code == 200


def test_dispatch_offers_only_nearby_online_couriers(customer, address, product, courier, admin_user):
    far = make_courier(admin_user, "+998971000002", location=FAR)
    make_courier(admin_user, "+998971000003", location=NEAR_HOME, online=False)
    order = place_order(customer, address, product)
    offers = run_dispatch(order.id)
    assert [o.courier_id for o in offers] == [courier.pk]
    assert far.pk not in [o.courier_id for o in offers]
    listed = client_for(courier).get("/api/v1/courier/offers/").json()["data"]
    assert listed[0]["orders"][0]["order_number"] == order.order_number


def test_accept_offer_assigns_order(customer, address, product, courier):
    order = place_order(customer, address, product)
    offer = run_dispatch(order.id)[0]
    r = client_for(courier).post(f"/api/v1/courier/offers/{offer.id}/accept/")
    assert r.status_code == 200, r.content
    order.refresh_from_db()
    assert order.status == OrderStatus.ACCEPTED and order.courier_id == courier.pk


def test_only_first_acceptance_wins(customer, address, product, courier, admin_user):
    other = make_courier(admin_user, "+998971000004", location=NEAR_HOME)
    order = place_order(customer, address, product)
    offers = {o.courier_id: o for o in run_dispatch(order.id)}
    assert set(offers) == {courier.pk, other.pk}
    accept_offer(offers[courier.pk].id, courier)
    r = client_for(other).post(f"/api/v1/courier/offers/{offers[other.pk].id}/accept/")
    assert r.status_code == 409 and r.json()["error"]["code"] in ("ORDER_ALREADY_ASSIGNED", "OFFER_NOT_AVAILABLE")
    assert DispatchOffer.objects.get(pk=offers[other.pk].id).status == "SUPERSEDED"


@pytest.mark.django_db(transaction=True)
def test_concurrent_acceptance_assigns_exactly_once(customer, address, product, admin_user, sys_settings):
    couriers = [make_courier(admin_user, f"+99897100010{i}", location=NEAR_HOME) for i in range(3)]
    SystemSettings.objects.filter(id=1).update(offer_fanout=5)
    from django.core.cache import cache

    cache.clear()
    order = place_order(customer, address, product)  # commit triggers the dispatch task (eager Celery)
    run_dispatch(order.id)
    offers = list(DispatchOffer.objects.filter(offer_orders__order=order, status="PENDING"))
    assert len(offers) == 3
    results, barrier = [], threading.Barrier(3)

    def worker(offer, courier):
        try:
            barrier.wait()
            accept_offer(offer.id, courier)
            results.append("ok")
        except Exception as exc:  # noqa: BLE001
            results.append(getattr(exc, "code", repr(exc)))
        finally:
            connection.close()

    by_courier = {o.courier_id: o for o in offers}
    threads = [threading.Thread(target=worker, args=(by_courier[c.pk], c)) for c in couriers]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("ok") == 1, results
    order.refresh_from_db()
    assert order.status == OrderStatus.ACCEPTED and order.courier_id in {c.pk for c in couriers}


def test_reject_and_redispatch_to_next_courier(customer, address, product, courier, admin_user, sys_settings):
    sys_settings.offer_fanout = 1
    sys_settings.save()
    second = make_courier(admin_user, "+998971000005", location=(41.322, 69.29))
    order = place_order(customer, address, product)
    first_offer = run_dispatch(order.id)[0]
    assert first_offer.courier_id == courier.pk
    reject_offer(first_offer.id, courier, "busy")
    next_offers = run_dispatch(order.id)
    assert [o.courier_id for o in next_offers] == [second.pk]


def test_offer_expiry_triggers_redispatch(customer, address, product, courier, admin_user, sys_settings):
    sys_settings.offer_fanout = 1
    sys_settings.save()
    second = make_courier(admin_user, "+998971000006", location=(41.322, 69.29))
    order = place_order(customer, address, product)
    offer = run_dispatch(order.id)[0]
    DispatchOffer.objects.filter(pk=offer.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
    assert expire_offers() == 1
    r = client_for(courier).post(f"/api/v1/courier/offers/{offer.id}/accept/")
    assert r.status_code == 409
    assert [o.courier_id for o in run_dispatch(order.id)] == [second.pk]


def test_batching_two_nearby_orders(customer, other_customer, address, product, courier, sys_settings):
    from apps.addresses.services import create_address

    addr2 = create_address(other_customer, {"title": "HOME", "full_address": "Qo'shni uy", "latitude": HOME[0] + 0.002, "longitude": HOME[1] + 0.002})
    o1 = place_order(customer, address, product)
    o2 = place_order(other_customer, addr2, product)
    offer = run_dispatch(o1.id)[0]
    assert offer.is_batch and set(offer.orders.values_list("id", flat=True)) == {o1.id, o2.id}
    payload = client_for(courier).get("/api/v1/courier/offers/").json()["data"][0]
    assert payload["order_count"] == 2 and payload["is_batch"]
    accept_offer(offer.id, courier)
    assert set(Order.objects.filter(courier=courier).values_list("status", flat=True)) == {OrderStatus.ACCEPTED}


def test_batch_respects_capacity(customer, other_customer, address, product, admin_user, sys_settings):
    from apps.addresses.services import create_address

    small = make_courier(admin_user, "+998971000007", location=NEAR_HOME, capacity=30)  # one 19 L bottle only
    addr2 = create_address(other_customer, {"title": "HOME", "full_address": "Qo'shni", "latitude": HOME[0] + 0.002, "longitude": HOME[1] + 0.002})
    o1 = place_order(customer, address, product)
    place_order(other_customer, addr2, product)
    offers = run_dispatch(o1.id)
    assert offers and offers[0].courier_id == small.pk and not offers[0].is_batch


def test_batch_rejects_far_orders(customer, other_customer, address, product, courier, sys_settings):
    from apps.addresses.services import create_address

    addr2 = create_address(other_customer, {"title": "HOME", "full_address": "Uzoq", "latitude": FAR[0], "longitude": FAR[1]})
    o1 = place_order(customer, address, product)
    place_order(other_customer, addr2, product)
    assert not run_dispatch(o1.id)[0].is_batch


def test_admin_manual_assignment_and_reassignment(customer, address, product, courier, admin_user):
    other = make_courier(admin_user, "+998971000008", location=FAR)
    order = place_order(customer, address, product)
    c = client_for(admin_user)
    r = c.post(f"/api/v1/admin/orders/{order.id}/assign/", {"courier_id": str(courier.pk)}, format="json")
    assert r.json()["data"]["status"] == "ASSIGNED"
    r = c.post(f"/api/v1/admin/orders/{order.id}/assign/", {"courier_id": str(other.pk), "comment": "yaqinroq"}, format="json")
    data = r.json()["data"]
    assert data["status"] == "ASSIGNED" and data["courier"] == str(other.pk)
    r = client_for(other).post(f"/api/v1/courier/orders/{order.id}/accept/")
    assert r.json()["data"]["status"] == "ACCEPTED"
    assert client_for(courier).post(f"/api/v1/courier/orders/{order.id}/accept/").status_code in (404, 409)


def test_assignment_timeout_returns_order(customer, address, product, courier, admin_user):
    order = place_order(customer, address, product)
    admin_assign(order.id, courier.pk, admin_user)
    DispatchOffer.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    expire_offers()
    order.refresh_from_db()
    assert order.status == OrderStatus.READY_FOR_DISPATCH and order.courier_id is None


def test_courier_offline_reassign_policy(customer, address, product, courier, sys_settings):
    sys_settings.offline_active_order_policy = "REASSIGN"
    sys_settings.save()
    order = place_order(customer, address, product)
    accept_offer(run_dispatch(order.id)[0].id, courier)
    go_offline(courier)
    order.refresh_from_db()
    assert order.status == OrderStatus.READY_FOR_DISPATCH and order.courier_id is None


def test_courier_offline_keep_policy(customer, address, product, courier, sys_settings):
    order = place_order(customer, address, product)
    accept_offer(run_dispatch(order.id)[0].id, courier)
    go_offline(courier)
    order.refresh_from_db()
    assert order.status == OrderStatus.ACCEPTED


def test_no_courier_alerts_admins(customer, address, product, admin_user, sys_settings, django_capture_on_commit_callbacks):
    from apps.notifications.models import Notification

    order = place_order(customer, address, product)
    with django_capture_on_commit_callbacks(execute=True):
        assert run_dispatch(order.id) == []
    assert Notification.objects.filter(user=admin_user, type="order.no_courier").exists()


def test_courier_release_order(customer, address, product, courier):
    order = place_order(customer, address, product)
    accept_offer(run_dispatch(order.id)[0].id, courier)
    r = client_for(courier).post(f"/api/v1/courier/orders/{order.id}/release/", {"reason": "Mashina buzildi"}, format="json")
    assert r.status_code == 200
    order.refresh_from_db()
    assert order.status == OrderStatus.READY_FOR_DISPATCH
    assert CourierProfile.objects.get(user=courier).total_cancelled == 1
