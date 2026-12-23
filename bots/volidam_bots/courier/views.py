"""Texts and keyboards of the courier bot."""

from __future__ import annotations

from decimal import Decimal

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

from ..core.format import STATUS, balance_text, h, money

NO_NOTE, CHANGE_CASH = "✅ Izohsiz yakunlash", "✏️ Summani o'zgartirish"
START_SHIFT, END_SHIFT = "🟢 Ishni boshlash", "🔴 Ishni tugatish"
ACTIVE, STATS, HELP, CANCEL = "📋 Faol buyurtmalar", "📊 Statistika", "☎️ Yordam", "⬅️ Bekor qilish"
FAIL_REASONS = {
    "CUSTOMER_NO_ANSWER": "Mijoz javob bermadi", "CUSTOMER_NOT_FOUND": "Mijoz topilmadi", "CUSTOMER_REFUSED": "Mijoz rad etdi",
    "ADDRESS_INCORRECT": "Manzil noto'g'ri", "OTHER": "Boshqa sabab",
}
SHARE_LIVE = (
    "📍 <b>Jonli joylashuvni ulashing</b>, shunda yaqin buyurtmalar sizga keladi:\n\n"
    "1. 📎 tugmasini bosing\n2. «Joylashuv» ni tanlang\n3. «Jonli joylashuvni ulashish» → 8 soat"
)


def menu(online: bool) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=END_SHIFT if online else START_SHIFT)], [KeyboardButton(text=ACTIVE)],
            [KeyboardButton(text=STATS), KeyboardButton(text=HELP)],
        ],
        resize_keyboard=True, is_persistent=True,
    )


LOCATION_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text="📍 Joylashuvni yuborish", request_location=True)], [KeyboardButton(text=CANCEL)]], resize_keyboard=True,
)


def cash_keyboard(due: str) -> ReplyKeyboardMarkup:
    """The usual answer is one tap; any other sum is typed."""
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=money(due))], [KeyboardButton(text=CANCEL)]], resize_keyboard=True, input_field_placeholder="Olingan summa",
    )


def cash_question(total: str, settlement: dict) -> str:
    lines = [f"💵 Mijozdan olinadi: <b>{money(settlement['due'])}</b>"]
    if Decimal(settlement["balance"] or 0):
        lines += [f"Buyurtma: {money(total)}", balance_text(settlement["balance"])]
    return "\n".join([*lines, "", "Qancha oldingiz? Tugmani bosing yoki summani yozing."])


def note_question(cash: int | None, balance_after: Decimal, photo_required: bool) -> str:
    lines = []
    if cash is not None:
        lines.append(f"💵 Olindi: <b>{money(cash)}</b>")
        if balance_after:
            lines.append(f"{'⚠️ Mijozning qarzi' if balance_after < 0 else 'ℹ️ Mijozning ortiqcha puli'}: <b>{money(abs(balance_after))}</b>")
        lines.append("")
    if photo_required:
        lines.append("📷 Yetkazilgan suvni rasmga olib yuboring. Izohni rasm tagiga yozishingiz mumkin.")
    else:
        lines.append("🗒 Mijoz haqida izoh yozing. Uni administrator va keyingi safar kuryer ko'radi, mijoz ko'rmaydi.")
    return "\n".join(lines)


def note_keyboard(has_cash: bool, photo_required: bool) -> ReplyKeyboardMarkup:
    texts = [None if photo_required else NO_NOTE, CHANGE_CASH if has_cash else None, CANCEL]
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=t)] for t in texts if t], resize_keyboard=True)


def _button(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def order_card(o: dict) -> tuple[str, InlineKeyboardMarkup]:
    a, customer = o["delivery_address"], o["customer"]
    details = [f"{label} {h(a[key])}" for key, label in (("entrance", "kirish"), ("floor", "qavat"), ("apartment", "xonadon")) if a.get(key)]
    items = ", ".join(f"{h(i['product_name'])} × {i['quantity']}" for i in o["items"])
    paid = o["payment_status"] == "PAID"
    lines = [f"<b>{h(o['order_number'])}</b> · {STATUS.get(o['status'], o['status'])}", "", f"📍 {h(a['full_address'])}"]
    if details:
        lines.append(f"🏢 {', '.join(details)}")
    if a.get("instructions"):
        lines.append(f"💬 {h(a['instructions'])}")
    if o["notes"]:
        lines.append(f"📝 {h(o['notes'])}")
    lines += ["", f"👤 {h(customer['full_name'])}" + (f"\n📞 {h(customer['phone'])}" if customer.get("phone") else ""), f"📦 {items}"]
    settlement = o["settlement"]
    if o["payment_method"] == "CASH" and not paid:
        lines.append(f"💵 Mijozdan olinadi: <b>{money(settlement['due'])}</b>")
        if Decimal(settlement["balance"] or 0):
            lines.append(f"Buyurtma: {money(o['total_amount'])}")
    elif settlement["collected"] is not None:
        lines.append(f"✅ Olindi: {money(settlement['collected'])}")
    else:
        lines.append(f"✅ {money(o['total_amount'])} to'langan")
    if balance := balance_text(settlement["balance"]):
        lines.append(f"⚠️ {balance}")
    if o["customer_notes"]:
        lines += ["", "🗒 <b>Oldingi izohlar</b>", *(f"• {h(n['text'])}" for n in o["customer_notes"])]
    if o.get("delivery_review") == "PENDING":
        lines.append("\n🕵️ Yetkazish administrator tekshiruvida")
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=_order_buttons(o))


def _order_buttons(o: dict) -> list[list[InlineKeyboardButton]]:
    oid, status, point = o["id"], o["status"], o["destination"]
    rows = []
    if status == "ASSIGNED":
        rows.append([_button("✅ Qabul qilish", f"ord:accept:{oid}"), _button("✖️ Rad etish", f"ord:reject:{oid}")])
    elif status == "ACCEPTED":
        rows.append([_button("📦 Yukni oldim", f"ord:pickup:{oid}")])
        rows.append([_button("↩️ Buyurtmani qaytarish", f"ord:release:{oid}")])
    elif status == "PICKED_UP":
        rows.append([_button("🚚 Yo'lga chiqdim", f"ord:start:{oid}")])
    elif status == "ON_THE_WAY" and o.get("delivery_review") != "PENDING":
        rows.append([_button("✅ Yetkazdim", f"ord:deliver:{oid}")])
        rows.append([_button("⚠️ Yetkazib bo'lmadi", f"ord:fail:{oid}")])
    if status in ("ASSIGNED", "ACCEPTED", "PICKED_UP", "ON_THE_WAY"):
        url = f"https://yandex.uz/maps/?rtext=~{point['latitude']},{point['longitude']}&rtt=auto"
        rows.append([InlineKeyboardButton(text="🗺 Yo'nalishni ochish", url=url)])
    return rows


def fail_keyboard(order_id: str) -> InlineKeyboardMarkup:
    rows = [[_button(text, f"fail:{code}:{order_id}")] for code, text in FAIL_REASONS.items()]
    return InlineKeyboardMarkup(inline_keyboard=[*rows, [_button(CANCEL, f"ord:show:{order_id}")]])


def confirm_release(order_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_button("Ha, qaytaraman", f"ord:released:{order_id}"), _button("Yo'q", f"ord:show:{order_id}")]])
