"""Phone verification used by both bots: contact button, SMS code and, for customers, a name."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)

from .api import ApiError, UserApi
from .errors import explain
from .format import h

ShowHome = Callable[[Message, UserApi, dict], Awaitable[None]]
CODE_OVER = {"OTP_EXPIRED", "OTP_ATTEMPTS_EXCEEDED"}


class Onboarding(StatesGroup):
    phone = State()
    code = State()
    name = State()


@dataclass(frozen=True, slots=True)
class OnboardingTexts:
    welcome: str
    code_sent: str


PHONE_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text="📱 Raqamni ulashish", request_contact=True)]], resize_keyboard=True, one_time_keyboard=True,
)
CODE_KEYBOARD = InlineKeyboardMarkup(inline_keyboard=[[
    InlineKeyboardButton(text="🔄 Yangi kod", callback_data="otp:resend"), InlineKeyboardButton(text="✏️ Boshqa raqam", callback_data="otp:phone"),
]])


def pretty_phone(phone: str) -> str:
    d = phone.lstrip("+")
    return f"+{d[:3]} {d[3:5]} {d[5:8]} {d[8:10]} {d[10:]}" if len(d) == 12 else f"+{d}"


def onboarding_router(texts: OnboardingTexts, show_home: ShowHome) -> Router:
    router = Router(name="onboarding")

    async def ask_phone(message: Message, state: FSMContext, text: str) -> None:
        await state.clear()
        await state.set_state(Onboarding.phone)
        await message.answer(text, reply_markup=PHONE_KEYBOARD)

    async def send_code(message: Message, state: FSMContext, api: UserApi, phone: str) -> None:
        try:
            await api.post("/bot/otp/request/", {"phone": phone})
            text = texts.code_sent
        except ApiError as exc:
            if exc.code != "OTP_COOLDOWN":
                raise
            text = "📨 Kod hozirgina yuborilgan edi. SMSdagi kodni shu yerga yozing."
        await state.set_state(Onboarding.code)
        await state.update_data(phone=phone)
        # Two messages: one removes the phone button, the other carries inline buttons.
        await message.answer(f"📨 {pretty_phone(phone)}", reply_markup=ReplyKeyboardRemove())
        await message.answer(text, reply_markup=CODE_KEYBOARD)

    @router.message(CommandStart())
    async def start(message: Message, state: FSMContext, api: UserApi) -> None:
        session = await api.get("/bot/session/")
        if session["linked"]:
            await state.clear()
            await show_home(message, api, session["user"])
        else:
            await ask_phone(message, state, texts.welcome)

    @router.message(F.contact)
    async def contact(message: Message, state: FSMContext, api: UserApi) -> None:
        if message.contact.user_id != message.from_user.id:
            await message.answer("🙋 Iltimos, o'zingizning raqamingizni pastdagi tugma orqali yuboring.", reply_markup=PHONE_KEYBOARD)
            return
        await send_code(message, state, api, "+" + message.contact.phone_number.lstrip("+"))

    @router.message(Onboarding.phone)
    async def phone_not_shared(message: Message) -> None:
        await message.answer("👇 Raqamni yozish shart emas, pastdagi tugmani bosing.", reply_markup=PHONE_KEYBOARD)

    @router.callback_query(F.data == "otp:phone")
    async def change_phone(callback: CallbackQuery, state: FSMContext) -> None:
        await callback.answer()
        await ask_phone(callback.message, state, "📱 Raqamni qaytadan ulashing.")

    @router.callback_query(F.data == "otp:resend")
    async def resend(callback: CallbackQuery, state: FSMContext, api: UserApi) -> None:
        phone = (await state.get_data()).get("phone")
        if phone is None:
            await callback.answer("Avval /start ni bosing.", show_alert=True)
            return
        await api.post("/bot/otp/request/", {"phone": phone})
        await callback.answer("Yangi kod yuborildi")

    @router.message(Onboarding.code)
    async def code(message: Message, state: FSMContext, api: UserApi) -> None:
        digits = "".join(ch for ch in message.text or "" if ch.isdigit())
        if not 4 <= len(digits) <= 8:
            await message.answer("🔢 SMSdagi raqamli kodni yuboring.", reply_markup=CODE_KEYBOARD)
            return
        phone = (await state.get_data())["phone"]
        try:
            result = await api.post("/bot/otp/verify/", {"phone": phone, "code": digits, "username": message.from_user.username or ""})
        except ApiError as exc:
            if exc.code != "INVALID_OTP" and exc.code not in CODE_OVER:
                raise
            await message.answer(explain(exc), reply_markup=CODE_KEYBOARD)
            return
        if result["status"] == "linked":
            await state.clear()
            await show_home(message, api, result["user"])
            return
        await state.set_state(Onboarding.name)
        await state.update_data(token=result["registration_token"])
        suggested = message.from_user.full_name
        await message.answer(
            "✅ Raqam tasdiqlandi!\n\nIsmingiz nima? Kuryer sizga shu ism bilan murojaat qiladi.",
            reply_markup=ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=suggested)]], resize_keyboard=True, one_time_keyboard=True),
        )

    @router.message(Onboarding.name)
    async def name(message: Message, state: FSMContext, api: UserApi) -> None:
        full_name = " ".join((message.text or "").split())
        if not 2 <= len(full_name) <= 150 or full_name.startswith("/"):
            await message.answer("✍️ Ismingizni matn ko'rinishida yozing (kamida 2 ta harf).")
            return
        token = (await state.get_data())["token"]
        result = await api.post(
            "/bot/register/", {"registration_token": token, "full_name": full_name, "username": message.from_user.username or ""},
        )
        await state.clear()
        await message.answer(f"🎉 Xush kelibsiz, {h(full_name)}!")
        await show_home(message, api, result["user"])

    return router
