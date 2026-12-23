"""Event handlers.

``notifications`` consumer: turns domain events into persistent in-app
notifications + push messages for customers/couriers/admins.
"""

from __future__ import annotations

from .registry import handles

ORDER_STATUS_TEXT = {
    "CONFIRMED": ("Buyurtma qabul qilindi", "Buyurtmangiz {n} tasdiqlandi."),
    "PREPARING": ("Buyurtma tayyorlanmoqda", "Buyurtmangiz {n} tayyorlanmoqda."),
    "ACCEPTED": ("Kuryer biriktirildi", "Kuryer buyurtmangiz {n} ni qabul qildi."),
    "PICKED_UP": ("Kuryer yo'lda", "Kuryer {n} buyurtmani olib chiqdi."),
    "ON_THE_WAY": ("Kuryer yo'lda", "Buyurtmangiz {n} yo'lda."),
    "DELIVERED": ("Yetkazildi", "Buyurtmangiz {n} yetkazildi. Rahmat!"),
    "CANCELLED": ("Buyurtma bekor qilindi", "Buyurtmangiz {n} bekor qilindi."),
    "FAILED_DELIVERY": ("Yetkazib bo'lmadi", "Buyurtma {n} yetkazilmadi. Operator siz bilan bog'lanadi."),
}


@handles("order.created", consumer="notifications")
def notify_order_created(envelope: dict) -> None:
    from apps.notifications.services import notify_user

    p = envelope["payload"]
    # Cash orders are confirmed in the same transaction, and that notification is pushed too.
    notify_user(
        p["customer_id"], "Buyurtma yaratildi", f"Buyurtmangiz {p['order_number']} qabul qilindi.", type_="order.created",
        data={"order_id": p["order_id"], "order_number": p["order_number"]}, push=False,
    )


@handles("order.status_changed", consumer="notifications")
def notify_order_status(envelope: dict) -> None:
    from apps.notifications.services import notify_user

    p = envelope["payload"]
    text = ORDER_STATUS_TEXT.get(p["new_status"])
    if not text:
        return
    notify_user(
        p["customer_id"], text[0], text[1].format(n=p["order_number"]), type_=f"order.{p['new_status'].lower()}",
        data={"order_id": p["order_id"], "order_number": p["order_number"], "status": p["new_status"], "deep_link": f"volidam://orders/{p['order_id']}"},
    )


@handles("payment.succeeded", consumer="notifications")
def notify_payment_success(envelope: dict) -> None:
    from apps.notifications.services import notify_user

    p = envelope["payload"]
    notify_user(
        p["customer_id"], "To'lov qabul qilindi", f"{p['order_number']} uchun {p.get('collected_amount', p['amount'])} so'm to'lov qabul qilindi.",
        type_="payment.succeeded", data={"order_id": p["order_id"]},
    )


@handles("payment.failed", consumer="notifications")
def notify_payment_failed(envelope: dict) -> None:
    from apps.notifications.services import notify_admins, notify_user

    p = envelope["payload"]
    if p.get("customer_id"):
        notify_user(p["customer_id"], "To'lov amalga oshmadi", f"{p['order_number']} uchun to'lov amalga oshmadi.", type_="payment.failed", data={"order_id": p["order_id"]})
    notify_admins("To'lov xatosi", f"{p['order_number']}: {p.get('reason', '')}", type_="payment.failed", data={"order_id": p["order_id"]})


@handles("courier.assigned", consumer="notifications")
def notify_courier_assigned(envelope: dict) -> None:
    from apps.notifications.services import notify_user

    p = envelope["payload"]
    notify_user(
        p["courier_id"], "Yangi buyurtma biriktirildi", f"Sizga {p['order_number']} buyurtmasi biriktirildi.",
        type_="courier.assigned", data={"order_id": p["order_id"]},
    )


@handles("delivery.location_mismatch", consumer="notifications")
def notify_location_mismatch(envelope: dict) -> None:
    from apps.notifications.services import notify_admins

    p = envelope["payload"]
    notify_admins(
        "GPS nomuvofiqligi", f"{p['order_number']}: yetkazish nuqtasi {int(p['distance_m'])} m uzoqlikda ({p['result']}).",
        type_="delivery.location_mismatch", data={"order_id": p["order_id"], "proof_id": p["proof_id"]},
    )


@handles("order.failed_delivery", consumer="notifications")
def notify_failed_delivery_admin(envelope: dict) -> None:
    from apps.notifications.services import notify_admins

    p = envelope["payload"]
    notify_admins("Yetkazib bo'lmadi", f"{p['order_number']}: {p.get('reason', '')}", type_="order.failed_delivery", data={"order_id": p["order_id"]})


@handles(
    "order.created", "order.status_changed", "payment.succeeded", "payment.failed", "payment.refunded",
    "courier.assigned", "delivery.completed", "delivery.location_mismatch", consumer="audit",
)
def audit_trail(envelope: dict) -> None:
    from apps.audit.models import AuditLog

    AuditLog.objects.create(
        action=f"event.{envelope['event_type']}", target_type=envelope["aggregate_type"],
        target_id=envelope["aggregate_id"], metadata={"event_id": envelope["event_id"]},
    )
