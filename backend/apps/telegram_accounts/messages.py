"""Uzbek texts and buttons of the Telegram notifications (plan, section 4)."""

from __future__ import annotations

from decimal import Decimal
from html import escape

from django.conf import settings
from django.utils import timezone

from apps.notifications.models import Notification
from apps.orders.models import TRACKABLE_COURIER_STATUSES, Order, PaymentMethod
from apps.payments.balance import cash_due, customer_balance
from apps.payments.services import active_payment

Rendered = tuple[str, dict | None]

COURIER_APP = "/courier"
# In-app only: these happen seconds apart from a message the person already gets.
SILENT_TYPES = frozenset({"order.confirmed", "order.preparing", "order.picked_up", "courier.assigned"})
# The courier still has these orders, so the button opens the order itself.
COURIER_ORDER_TYPES = frozenset({"courier.proof_approved", "courier.proof_rejected"})


def money(value) -> str:
    return f"{Decimal(value):,.0f}".replace(",", " ")


def _balance_line(balance: Decimal) -> str:
    if not balance:
        return ""
    return f"Qarzingiz: <b>{money(-balance)} so'm</b>\n" if balance < 0 else f"Ortiqcha to'lovingiz: <b>{money(balance)} so'm</b>\n"


def _open_button(text: str, path: str) -> dict | None:
    if not settings.MINI_APP_URL:
        return None
    return {"inline_keyboard": [[{"text": text, "web_app": {"url": f"{settings.MINI_APP_URL.rstrip('/')}{path}"}}]]}


def _order_button(order: Order) -> dict | None:
    return _open_button("📦 Buyurtmani ochish", f"/orders/{order.pk}")


def _courier_lines(order: Order) -> str:
    """The phone is shown only while this courier is handling this order."""
    if not order.courier_id or order.status not in TRACKABLE_COURIER_STATUSES:
        return ""
    return f"Kuryer: <b>{escape(order.courier.full_name)}</b>\nTelefon: {escape(order.courier.phone)}\n"


def _created(order: Order, _) -> Rendered:
    if order.payment_method == PaymentMethod.CLICK:
        text = (
            f"🛒 <b>Buyurtmangiz qabul qilindi!</b>\n\nBuyurtma ID: <b>{order.order_number}</b>\nSumma: {money(order.total_amount)} so'm\n"
            "Holati: To'lov kutilmoqda\n\nTo'lov tushishi bilan buyurtmani kuryerga topshiramiz."
        )
        return text, _open_button("💳 To'lovga o'tish", f"/orders/{order.pk}")
    balance = customer_balance(order.customer_id)
    total = f"{_balance_line(balance)}Kuryerga berasiz: <b>{money(cash_due(order.total_amount, balance))} so'm</b>\n" if balance else ""
    text = (
        f"🛒 <b>Buyurtmangiz qabul qilindi!</b>\n\nBuyurtma ID: <b>{order.order_number}</b>\nSumma: {money(order.total_amount)} so'm (naqd)\n{total}"
        "Holati: Qabul qilindi\n\nBuyurtmangiz kuryerga biriktirilishini kuting."
    )
    return text, _order_button(order)


def _paid(order: Order, _) -> Rendered | None:
    if order.payment_method != PaymentMethod.CLICK:
        return None  # cash is confirmed at the door, right before the "delivered" message
    return f"💳 <b>To'lov muvaffaqiyatli!</b>\n\nBuyurtma: <b>{order.order_number}</b>\nTo'lov: {money(order.total_amount)} UZS\nHolati: To'landi.", _order_button(order)


def _accepted(order: Order, _) -> Rendered:
    return (
        f"🚚 <b>Kuryer buyurtmangizni qabul qildi!</b>\n\nBuyurtma: <b>{order.order_number}</b>\n{_courier_lines(order)}\n"
        "Buyurtmangiz yetkazib berishga tayyorlanmoqda.", _order_button(order),
    )


def _on_the_way(order: Order, _) -> Rendered:
    return f"📍 <b>Buyurtmangiz yo'lda!</b>\n\nBuyurtma: <b>{order.order_number}</b>\n{_courier_lines(order)}", _order_button(order)


def _delivered(order: Order, _) -> Rendered:
    stars = [{"text": f"{n} ⭐️", "callback_data": f"rate:{n}:{order.pk}"} for n in range(1, 6)]
    payment = active_payment(order)
    paid = f"Summa: {money(order.total_amount)} so'm\nKuryer oldi: {money(payment.collected_amount)} so'm\n" if payment and payment.collected_amount is not None else ""
    money_lines = paid + _balance_line(customer_balance(order.customer_id))
    return f"✅ <b>Buyurtmangiz yetkazib berildi!</b>\n\nBuyurtma: <b>{order.order_number}</b>\n{money_lines}\nXizmatimizni baholang:", {"inline_keyboard": [stars]}


def _cancelled(order: Order, _) -> Rendered:
    reason = f"\nSabab: {escape(order.cancel_reason)}" if order.cancel_reason else ""
    return f"❌ <b>Buyurtma bekor qilindi</b>\n\nBuyurtma: <b>{order.order_number}</b>{reason}", _open_button("💧 Yangi buyurtma", "/")


ORDER_RENDERERS = {
    "order.created": _created, "payment.succeeded": _paid, "order.accepted": _accepted, "order.on_the_way": _on_the_way,
    "order.delivered": _delivered, "order.cancelled": _cancelled,
}


def render(n: Notification) -> Rendered | None:
    """Return the message for a notification, or None when Telegram should stay silent."""
    if n.type in SILENT_TYPES:
        return None
    renderer = ORDER_RENDERERS.get(n.type)
    if renderer:
        order = Order.objects.select_related("courier").filter(pk=n.data.get("order_id")).first()
        return renderer(order, n) if order else None
    button = None
    if n.type.startswith("courier."):
        path = f"/orders/{n.data['order_id']}" if n.type in COURIER_ORDER_TYPES else "/"
        button = _open_button("📱 Ilovani ochish", COURIER_APP + path)
    return f"<b>{escape(n.title)}</b>\n\n{escape(n.body)}", button


def render_offer(payload: dict) -> Rendered:
    """Dispatch offer for a courier. ``payload`` comes from ``dispatch.services.offer_payload``."""
    title = "📌 Sizga buyurtma biriktirildi" if payload["kind"] == "ASSIGNMENT" else f"🔔 {payload['title']}"
    lines = [f"<b>{escape(title)}</b>", ""]
    for i, o in enumerate(payload["orders"], 1):
        prefix = f"{i}. " if payload["is_batch"] else ""
        cash = "naqd" if o["payment_method"] == PaymentMethod.CASH else "to'langan"
        lines += [f"{prefix}<b>{o['order_number']}</b>", f"📍 {escape(o['address'] or '')}", f"📦 {o['item_count']} dona · 💵 {money(o['total_amount'])} so'm ({cash})", ""]
    if payload["route_km"] is not None:
        lines.append(f"🛣 Taxminan {payload['route_km']} km, {round(payload['estimated_minutes'] or 0)} daqiqa")
    expires = timezone.localtime(timezone.datetime.fromisoformat(payload["expires_at"]))
    lines.append(f"⏱ Javob berish muddati: {expires:%H:%M:%S} gacha")
    oid = payload["offer_id"]
    keyboard = [[{"text": "✅ Qabul qilish", "callback_data": f"offer:a:{oid}"}, {"text": "✖️ Rad etish", "callback_data": f"offer:r:{oid}"}]]
    if app := _open_button("📱 Ilovada ko'rish", f"{COURIER_APP}/"):
        keyboard += app["inline_keyboard"]
    return "\n".join(lines), {"inline_keyboard": keyboard}


OFFER_CLOSED = {
    "EXPIRED": "⌛️ Taklif muddati tugadi.",
    "SUPERSEDED": "ℹ️ Buyurtma boshqa kuryerga berildi yoki bekor qilindi.",
}
