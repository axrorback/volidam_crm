from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from ..core.api import UserApi
from ..core.format import STATUS, balance_text, h, money
from ..core.onboarding import OnboardingTexts, onboarding_router, pretty_phone
from ..core.runtime import replace

ORDERS, PROFILE, HELP = "📦 Buyurtmalarim", "👤 Profilim", "☎️ Yordam"
MENU = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text=ORDERS)], [KeyboardButton(text=PROFILE), KeyboardButton(text=HELP)]],
    resize_keyboard=True, is_persistent=True,
)
SKIP = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="O'tkazib yuborish", callback_data="rate:skip")]])


class Review(StatesGroup):
    comment = State()


def customer_routers(mini_app_url: str) -> list[Router]:
    """``mini_app_url`` may be empty in development; then the app buttons are left out."""
    router = Router(name="customer")

    def app_button(text: str, path: str = "/") -> InlineKeyboardButton:
        return InlineKeyboardButton(text=text, web_app=WebAppInfo(url=f"{mini_app_url}{path}"))

    def order_keyboard() -> InlineKeyboardMarkup | None:
        # An inline button, not a reply-keyboard one: only inline and menu buttons pass signed initData.
        return InlineKeyboardMarkup(inline_keyboard=[[app_button("💧 Suv buyurtma qilish")]]) if mini_app_url else None

    async def show_home(message: Message, api: UserApi, user: dict) -> None:
        await message.answer(f"Assalomu alaykum, <b>{h(user['full_name'])}</b>! 👋", reply_markup=MENU)
        if mini_app_url:
            await message.answer("Toza suv bir necha daqiqada eshigingizda. Boshlaymizmi?", reply_markup=order_keyboard())
        else:
            await message.answer("Buyurtma berish oynasi tez orada ochiladi.")

    texts = OnboardingTexts(
        welcome="💧 <b>Volidam</b>ga xush kelibsiz!\n\nSuv buyurtma qilish uchun telefon raqamingizni tasdiqlang. Bu faqat bir marta kerak bo'ladi.",
        code_sent="SMS orqali kod yubordik. Kodni shu yerga yozing.",
    )

    @router.message(F.text == ORDERS)
    @router.message(Command("orders"))
    async def orders(message: Message, state: FSMContext, api: UserApi) -> None:
        await state.clear()
        items = (await api.get("/orders/", page_size=5))["results"]
        if not items:
            await message.answer("Hali buyurtmangiz yo'q. Birinchisini hozir bering!", reply_markup=order_keyboard())
            return
        lines = ["<b>Oxirgi buyurtmalaringiz</b>", ""]
        for o in items:
            lines += [f"<b>{h(o['order_number'])}</b> · {money(o['total_amount'])}", STATUS.get(o["status"], o["status"]), ""]
        rows = [[app_button(f"📄 {o['order_number']}", f"/orders/{o['id']}")] for o in items] if mini_app_url else []
        await message.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=rows) if rows else None)

    @router.message(F.text == PROFILE)
    @router.message(Command("profile"))
    async def profile(message: Message, state: FSMContext, api: UserApi) -> None:
        await state.clear()
        me = await api.get("/customers/me/")
        balance = balance_text(me["balance"])
        await message.answer(
            f"👤 <b>{h(me['full_name'])}</b>\n📱 {pretty_phone(me['phone'])}\n\n"
            f"Yetkazilgan buyurtmalar: <b>{me['completed_orders']}</b>\nSaqlangan manzillar: <b>{len(me['addresses'])}</b>"
            + (f"\n\n💵 {balance}\nKeyingi naqd buyurtmada hisobga olinadi." if balance else ""),
        )

    @router.message(F.text == HELP)
    @router.message(Command("help"))
    async def help_(message: Message, state: FSMContext, api: UserApi) -> None:
        await state.clear()
        phone = (await api.get("/config/"))["support_phone"]
        contact = f"Operator: {h(phone)}" if phone else "Savolingizni ilovadagi buyurtma sahifasidan yuborishingiz mumkin."
        await message.answer(
            "☎️ <b>Yordam</b>\n\n1. «Suv buyurtma qilish» tugmasini bosing.\n2. Mahsulot va manzilni tanlang.\n"
            f"3. Buyurtma holatini shu chatda kuzating.\n\n{contact}", reply_markup=order_keyboard(),
        )

    @router.callback_query(F.data == "rate:skip")
    async def skip_comment(callback: CallbackQuery, state: FSMContext) -> None:
        await state.clear()
        await callback.answer()
        await replace(callback, "🙏 Bahoingiz uchun rahmat!")

    @router.callback_query(F.data.regexp(r"^rate:([1-5]):([0-9a-f-]{36})$"))
    async def rate(callback: CallbackQuery, state: FSMContext, api: UserApi) -> None:
        _, stars, order_id = callback.data.split(":")
        await api.post(f"/orders/{order_id}/rating/", {"stars": int(stars)})
        await callback.answer("Rahmat!")
        await state.set_state(Review.comment)
        await state.update_data(order_id=order_id, stars=int(stars))
        question = "Nima yoqdi?" if int(stars) >= 4 else "Nimani yaxshilashimiz kerak?"
        await replace(callback, f"{'⭐️' * int(stars)}\n\n{question} Izohingizni yozib yuboring.", SKIP)

    @router.message(Review.comment, F.text)
    async def comment(message: Message, state: FSMContext, api: UserApi) -> None:
        data = await state.get_data()
        await api.post(f"/orders/{data['order_id']}/rating/", {"stars": data["stars"], "comment": message.text[:500]})
        await state.clear()
        await message.answer("🙏 Izohingiz uchun rahmat!", reply_markup=MENU)

    @router.message(StateFilter(None))
    async def fallback(message: Message, api: UserApi) -> None:
        if not (await api.get("/bot/session/"))["linked"]:
            await message.answer("👋 Boshlash uchun /start ni bosing.")
            return
        await message.answer("Buyurtma berish uchun tugmani bosing 👇", reply_markup=order_keyboard() or MENU)

    # Menu buttons must work even in the middle of a review, so `customer` handles them before states;
    # onboarding goes first because it owns /start and contacts.
    return [onboarding_router(texts, show_home), router]
