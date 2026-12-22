from __future__ import annotations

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


def h(value) -> str:
    return escape(str(value or ""))
