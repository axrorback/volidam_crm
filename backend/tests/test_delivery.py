import pytest
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.delivery.models import DeliveryProof
from apps.dispatch.engine import run_dispatch
from apps.dispatch.services import accept_offer
from apps.events.models import OutboxEvent
from apps.inventory.models import Stock
from apps.orders.models import OrderStatus

from .conftest import FAR, HOME, client_for, jpeg, pay_with_click, place_order, run_outbox

pytestmark = pytest.mark.django_db


@pytest.fixture
def strict_proof(sys_settings):
    """Photo and GPS checks are off by default; an administrator can switch them on."""
    sys_settings.delivery_photo_required = sys_settings.delivery_location_required = True
    sys_settings.save()


@pytest.fixture
def on_the_way(customer, address, product, courier):
    order = place_order(customer, address, product, qty=2)
    accept_offer(run_dispatch(order.id)[0].id, courier)
    c = client_for(courier)
    assert c.post(f"/api/v1/courier/orders/{order.id}/pickup/").json()["data"]["status"] == "PICKED_UP"
    stock = Stock.objects.get(product=product)
    assert (stock.quantity, stock.reserved) == (98, 0)  # issued from warehouse
    assert c.post(f"/api/v1/courier/orders/{order.id}/start/").json()["data"]["status"] == "ON_THE_WAY"
    order.refresh_from_db()
    return order


def _complete(courier, order, lat, lng, accuracy=8, source="camera", color=(10, 120, 200)):
    return client_for(courier).post(
        f"/api/v1/courier/orders/{order.id}/complete/",
        {"photo": jpeg(color=color), "latitude": lat, "longitude": lng, "accuracy": accuracy,
         "captured_at": timezone.now().isoformat(), "capture_source": source},
        format="multipart",
    )


def test_customer_contact_visible_to_assigned_courier(on_the_way, courier, customer):
    data = client_for(courier).get(f"/api/v1/courier/orders/{on_the_way.id}/").json()["data"]
    assert data["customer"]["phone"] == customer.phone


def test_cash_must_be_collected_first(on_the_way, courier):
    r = _complete(courier, on_the_way, *HOME)
    assert r.json()["error"]["code"] == "CASH_NOT_CONFIRMED"


def test_cash_can_be_corrected_until_delivery(on_the_way, courier):
    c = client_for(courier)
    url = f"/api/v1/courier/orders/{on_the_way.id}/cash-collected/"
    assert c.post(url, {"amount": "1000"}, format="json").json()["data"]["payment_status"] == "PAID"
    data = c.post(url, {"amount": str(on_the_way.total_amount)}, format="json").json()["data"]
    assert data["settlement"]["collected"] == str(on_the_way.total_amount)
    c.post(url, {"amount": str(on_the_way.total_amount)}, format="json")
    events = on_the_way.payments.get().events
    assert events.filter(event="cash.collected").count() == events.filter(event="cash.corrected").count() == 1


def test_successful_delivery_with_proof(on_the_way, courier, strict_proof):
    client_for(courier).post(f"/api/v1/courier/orders/{on_the_way.id}/cash-collected/", {"amount": str(on_the_way.total_amount)}, format="json")
    r = _complete(courier, on_the_way, HOME[0] + 0.0003, HOME[1])
    assert r.status_code == 201, r.content
    data = r.json()["data"]
    assert data["verification"]["result"] == "VERIFIED" and data["order"]["status"] == "DELIVERED"
    proof = DeliveryProof.objects.get()
    assert proof.distance_m < 50 and proof.photo.storage.__class__.__name__ == "FileSystemStorage"
    assert "media" not in proof.photo.path or "private" in proof.photo.path
    assert OutboxEvent.objects.filter(event_type="delivery.completed").exists()


def test_gallery_images_rejected(on_the_way, courier):
    client_for(courier).post(f"/api/v1/courier/orders/{on_the_way.id}/cash-collected/", {"amount": str(on_the_way.total_amount)}, format="json")
    assert _complete(courier, on_the_way, *HOME, source="gallery").json()["error"]["code"] == "CAMERA_REQUIRED"


def test_poor_accuracy_does_not_auto_reject(on_the_way, courier, strict_proof):
    client_for(courier).post(f"/api/v1/courier/orders/{on_the_way.id}/cash-collected/", {"amount": str(on_the_way.total_amount)}, format="json")
    # 250 m away but accuracy radius 200 m -> effective 50 m -> verified
    r = _complete(courier, on_the_way, HOME[0] + 0.00225, HOME[1], accuracy=200)
    assert r.json()["data"]["order"]["status"] == "DELIVERED"


def test_gps_discrepancy_requires_review(on_the_way, courier, strict_proof, admin_user, django_capture_on_commit_callbacks):
    from apps.notifications.models import Notification

    client_for(courier).post(f"/api/v1/courier/orders/{on_the_way.id}/cash-collected/", {"amount": str(on_the_way.total_amount)}, format="json")
    r = _complete(courier, on_the_way, *FAR)
    data = r.json()["data"]
    assert data["verification"]["result"] == "CRITICAL" and data["verification"]["review_status"] == "PENDING"
    assert data["order"]["status"] == "ON_THE_WAY"
    on_the_way.refresh_from_db()
    assert on_the_way.is_flagged and on_the_way.delivery_review == "PENDING"
    assert AuditLog.objects.filter(action="delivery.location_mismatch").exists()
    run_outbox()
    assert Notification.objects.filter(user=admin_user, type="delivery.location_mismatch").exists()

    admin = client_for(admin_user)
    proof = DeliveryProof.objects.get()
    detail = admin.get(f"/api/v1/admin/delivery-proofs/{proof.id}/").json()["data"]
    assert detail["distance_m"] > 1000 and detail["photo_url"].endswith("/photo/")
    photo = admin.get(f"/api/v1/admin/delivery-proofs/{proof.id}/photo/")
    assert photo.status_code == 200 and photo["Cache-Control"] == "private, no-store"
    assert AuditLog.objects.filter(action="delivery.proof_photo_viewed").exists()
    assert client_for(courier).get(f"/api/v1/admin/delivery-proofs/{proof.id}/photo/").status_code == 403
    r = admin.post(f"/api/v1/admin/delivery-proofs/{proof.id}/review/", {"approve": True, "comment": "Mijoz tasdiqladi"}, format="json")
    assert r.json()["data"]["review_status"] == "APPROVED"
    on_the_way.refresh_from_db()
    assert on_the_way.status == OrderStatus.DELIVERED


def test_rejected_review_allows_new_proof(on_the_way, courier, strict_proof, admin_user):
    client_for(courier).post(f"/api/v1/courier/orders/{on_the_way.id}/cash-collected/", {"amount": str(on_the_way.total_amount)}, format="json")
    _complete(courier, on_the_way, *FAR)
    proof = DeliveryProof.objects.get()
    client_for(admin_user).post(f"/api/v1/admin/delivery-proofs/{proof.id}/review/", {"approve": False}, format="json")
    r = _complete(courier, on_the_way, *HOME, color=(200, 10, 10))
    assert r.json()["data"]["order"]["status"] == "DELIVERED"


def test_duplicate_photo_rejected(on_the_way, courier, strict_proof, admin_user):
    client_for(courier).post(f"/api/v1/courier/orders/{on_the_way.id}/cash-collected/", {"amount": str(on_the_way.total_amount)}, format="json")
    _complete(courier, on_the_way, *FAR)
    client_for(admin_user).post(f"/api/v1/admin/delivery-proofs/{DeliveryProof.objects.get().id}/review/", {"approve": False}, format="json")
    assert _complete(courier, on_the_way, *HOME).json()["error"]["code"] == "DUPLICATE_PHOTO"


def test_failed_delivery_and_return(on_the_way, courier, admin_user, product):
    r = client_for(courier).post(f"/api/v1/courier/orders/{on_the_way.id}/fail/", {"reason": "CUSTOMER_NO_ANSWER"}, format="json")
    assert r.json()["data"]["status"] == "FAILED_DELIVERY"
    r = client_for(admin_user).post(f"/api/v1/admin/orders/{on_the_way.id}/status/", {"action": "returned"}, format="json")
    assert r.json()["data"]["status"] == "RETURNED"
    assert Stock.objects.get(product=product).quantity == 100


def test_other_courier_cannot_touch_order(on_the_way, admin_user):
    from .conftest import make_courier

    intruder = make_courier(admin_user, "+998971000055", location=HOME)
    c = client_for(intruder)
    assert c.post(f"/api/v1/courier/orders/{on_the_way.id}/cash-collected/", {"amount": "1"}, format="json").status_code == 404
    assert _complete(intruder, on_the_way, *HOME).status_code == 404


def test_click_order_cannot_be_marked_paid_by_courier(customer, address, product, courier):
    order = place_order(customer, address, product, method="CLICK")
    pay_with_click(order.payments.get())
    accept_offer(run_dispatch(order.id)[0].id, courier)
    c = client_for(courier)
    c.post(f"/api/v1/courier/orders/{order.id}/pickup/")
    c.post(f"/api/v1/courier/orders/{order.id}/start/")
    r = c.post(f"/api/v1/courier/orders/{order.id}/cash-collected/", {"amount": str(order.total_amount)}, format="json")
    assert r.json()["error"]["code"] == "NOT_CASH_ORDER"
    assert _complete(courier, order, *HOME).json()["data"]["order"]["status"] == "DELIVERED"


def test_photo_and_location_are_asked_for_only_when_the_settings_say_so(on_the_way, courier, strict_proof, sys_settings):
    c = client_for(courier)
    url = f"/api/v1/courier/orders/{on_the_way.id}/complete/"
    body = {"cash_amount": str(on_the_way.total_amount)}
    assert c.post(url, body, format="json").json()["error"]["code"] == "PHOTO_REQUIRED"
    sys_settings.delivery_photo_required = False
    sys_settings.save()
    assert c.post(url, body, format="json").json()["error"]["code"] == "LOCATION_REQUIRED"
    on_the_way.refresh_from_db()
    assert on_the_way.payment_status == "UNPAID"  # a refused delivery takes no cash either
    sys_settings.delivery_location_required = False
    sys_settings.save()
    # A position far away is ignored while the check is off.
    data = c.post(url, body | {"latitude": FAR[0], "longitude": FAR[1]}, format="json").json()["data"]
    assert data["order"]["status"] == "DELIVERED" and data["verification"] == {"result": "NOT_CHECKED", "distance_m": None, "review_status": "NOT_REQUIRED"}
    proof = DeliveryProof.objects.get()
    assert not proof.photo and proof.captured_location is None
