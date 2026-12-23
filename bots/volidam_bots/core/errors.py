"""Uzbek explanations of API error codes, each saying what to do next."""

from __future__ import annotations

from .api import ApiError

GENERIC = "😕 Nimadir xato ketdi. Birozdan keyin qayta urinib ko'ring."
MESSAGES = {
    "NETWORK_ERROR": "📡 Server bilan aloqa yo'q. Bir daqiqadan keyin qayta urinib ko'ring.",
    "RATE_LIMITED": "⏳ Juda ko'p urinish bo'ldi. Bir daqiqadan keyin qayta urinib ko'ring.",
    "OTP_RATE_LIMITED": "⏳ Bu raqamga juda ko'p kod so'raldi. Bir soatdan keyin qayta urinib ko'ring.",
    "INVALID_OTP": "❌ Kod noto'g'ri. SMSni tekshirib, qayta yuboring.",
    "OTP_EXPIRED": "⌛️ Kodning muddati tugadi. Yangi kod so'rang.",
    "OTP_ATTEMPTS_EXCEEDED": "🔒 Kod bir necha marta noto'g'ri kiritildi. Yangi kod so'rang.",
    "REGISTRATION_EXPIRED": "⌛️ Ro'yxatdan o'tish vaqti tugadi. /start ni bosib qaytadan boshlang.",
    "ACCOUNT_SUSPENDED": "🚫 Hisobingiz vaqtincha to'xtatilgan. Operator bilan bog'laning.",
    "WRONG_APPLICATION": "ℹ️ Bu raqam xodim yoki kuryer hisobiga bog'langan, bu bot esa mijozlar uchun. Boshqa raqamli Telegram akkauntidan kiring.",
    "SMS_NOT_SENT": "📵 SMS yuborib bo'lmadi. Birozdan keyin raqamingizni qayta ulashing.",
    "TELEGRAM_NOT_LINKED": "👋 Avval telefon raqamingizni tasdiqlang: /start",
    "COURIER_NOT_AUTHORIZED": "🚫 Bu raqamga kuryer sifatida ruxsat berilmagan. Administrator bilan bog'laning.",
    "FORBIDDEN": "🚫 Bu amal uchun ruxsatingiz yo'q.",
    "NOT_FOUND": "🔎 Ma'lumot topilmadi. Ro'yxatni yangilab ko'ring.",
    "ORDER_NOT_DELIVERED": "ℹ️ Buyurtma yetkazilgandan keyin baholash mumkin.",
    "OFFER_EXPIRED": "⌛️ Taklif muddati tugadi.",
    "OFFER_NOT_AVAILABLE": "ℹ️ Bu taklif endi faol emas.",
    "ORDER_ALREADY_ASSIGNED": "ℹ️ Buyurtmani boshqa kuryer oldi.",
    "COURIER_OFFLINE": "🔴 Avval «Ishni boshlash» tugmasini bosing.",
    "COURIER_AT_CAPACITY": "📦 Faol buyurtmalaringiz ko'p. Avval ularni yetkazing.",
    "INVALID_STATUS_TRANSITION": "ℹ️ Buyurtma holati allaqachon o'zgargan. Ro'yxatni yangilang.",
    "INVALID_ORDER_STATE": "ℹ️ Buyurtma holati bu amalga mos emas. Ro'yxatni yangilang.",
    "CASH_NOT_CONFIRMED": "💵 Avval naqd pul olinganini tasdiqlang.",
    "LOCATION_REQUIRED": "📍 Joylashuv ham kerak. «Yetkazdim» tugmasini qayta bosing.",
    "PHOTO_REQUIRED": "📷 Yetkazilgan suvning rasmi kerak.",
    "PAYMENT_NOT_CONFIRMED": "💳 To'lov hali tasdiqlanmagan.",
    "REVIEW_PENDING": "🕵️ Bu yetkazish administrator tekshiruvida.",
    "DUPLICATE_PHOTO": "📷 Bu rasm avval ishlatilgan. Yangi rasm oling.",
    "PHOTO_STALE": "📷 Rasm eskirgan. Hozir yangi rasm oling.",
    "LOCATION_LOW_ACCURACY": "📍 GPS aniqligi past. Ochiq joyga chiqib, qayta yuboring.",
}


def explain(exc: ApiError) -> str:
    if exc.code == "OTP_COOLDOWN":
        wait = (exc.details or {}).get("retry_after", 60)
        return f"⏳ Yangi kodni {wait} soniyadan keyin so'rashingiz mumkin."
    return MESSAGES.get(exc.code, GENERIC)
