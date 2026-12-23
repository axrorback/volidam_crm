from __future__ import annotations

import re
from decimal import Decimal
from html import escape

STATUS = {
    "PENDING_PAYMENT": "💳 To'lov kutilmoqda", "CONFIRMED": "✅ Qabul qilindi", "PREPARING": "📦 Tayyorlanmoqda",
    "READY_FOR_DISPATCH": "🔎 Kuryer qidirilmoqda", "ASSIGNED": "📌 Kuryerga biriktirildi", "ACCEPTED": "🚚 Kuryer qabul qildi",
    "PICKED_UP": "📦 Kuryer yukni oldi", "ON_THE_WAY": "📍 Yo'lda", "DELIVERED": "✅ Yetkazildi", "CANCELLED": "❌ Bekor qilindi",
    "FAILED_DELIVERY": "⚠️ Yetkazib bo'lmadi", "RETURNED": "↩️ Qaytarildi",
}


def money(value) -> str:
    return f"{Decimal(value):,.0f}".replace(",", " ") + " so'm"


AMOUNT = re.compile(r"(\d{1,3}(?:[ .,]\d{3})+|\d{1,9})\s*(ming)?\s*(?:so['’ʻ`]?m)?", re.IGNORECASE)


def parse_money(text: str) -> int | None:
    """What people type as a sum: "24000", "24 000 so'm", "24.000" or "24 ming"."""
    found = AMOUNT.fullmatch(text.replace("\u00a0", " ").strip())
    if not found:
        return None
    value = int(re.sub(r"\D", "", found[1])) * (1000 if found[2] else 1)
    return value if value < 10**9 else None


def balance_text(value) -> str:
    """Whose money it is, in the words used for the customer."""
    value = Decimal(value or 0)
    if not value:
        return ""
    return f"Qarz: <b>{money(-value)}</b>" if value < 0 else f"Ortiqcha to'lov: <b>{money(value)}</b>"


def h(value) -> str:
    return escape(str(value or ""))
