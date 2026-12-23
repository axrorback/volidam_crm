from __future__ import annotations

from decimal import Decimal

from aiogram import Bot, F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo

from ..core.api import UserApi
from ..core.format import h, money, parse_money
from ..core.onboarding import OnboardingTexts, ShowHome, onboarding_router
from ..core.runtime import replace, set_buttons
from . import views
from .live_location import LiveLocations

UUID = r"([0-9a-f-]{36})$"
SIMPLE_ACTIONS = {
    "accept": ("accept/", "Qabul qilindi"), "pickup": ("pickup/", "Yuk olindi"), "start": ("start/", "Oq yo'l! Mijozga xabar berdik"),
}


class Delivery(StatesGroup):
    location = State()
    cash = State()
    note = State()


async def show_order(message: Message, order: dict) -> None:
    text, keyboard = views.order_card(order)
    await message.answer(text, reply_markup=keyboard)


def _show_home(app_url: str) -> ShowHome:
    async def show_home(message: Message, api: UserApi, user: dict) -> None:
        me = await api.get("/courier/profile/")
        text = f"Assalomu alaykum, <b>{h(user['full_name'])}</b>! 👋\n\n"
        text += f"🟢 Siz ishdasiz. Faol buyurtmalar: <b>{me['active_orders']}</b>" if me["is_online"] else "Buyurtma olish uchun ishni boshlang."
        await message.answer(text, reply_markup=views.menu(me["is_online"]))
        if app_url:
            # An inline button, not a reply-keyboard one: only inline and menu buttons pass signed initData.
            button = InlineKeyboardButton(text="📱 Ilovani ochish", web_app=WebAppInfo(url=app_url))
            await message.answer(
                "Buyurtmalar, xarita va natijalar ilovada. Xabarlar shu yerga ham keladi.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button]]),
            )

    return show_home


def _shift_router() -> Router:
    router = Router(name="shift")

    @router.message(F.text == views.START_SHIFT)
    async def go_online(message: Message, state: FSMContext, api: UserApi) -> None:
        await state.clear()
        await api.post("/courier/online/")
        await message.answer("🟢 Ish boshlandi!", reply_markup=views.menu(True))
        await message.answer(views.SHARE_LIVE)

    @router.message(F.text == views.END_SHIFT)
    async def go_offline(message: Message, state: FSMContext, api: UserApi, live: LiveLocations) -> None:
        await state.clear()
        me = await api.post("/courier/offline/")
        await live.forget(message.from_user.id)
        left = f"\n\n⚠️ Sizda hali {me['active_orders']} ta faol buyurtma bor." if me["active_orders"] else ""
        await message.answer(f"🔴 Ish tugadi. Dam oling!{left}", reply_markup=views.menu(False))

    @router.message(F.text == views.ACTIVE)
    @router.message(Command("orders"))
    async def active(message: Message, state: FSMContext, api: UserApi) -> None:
        await state.clear()
        orders = (await api.get("/courier/orders/", group="active"))["results"]
        if not orders:
            await message.answer("Hozircha faol buyurtma yo'q. Yangisi chiqsa, darhol yozamiz.")
        for order in orders:
            await show_order(message, order)

    @router.message(F.text == views.STATS)
    async def statistics(message: Message, state: FSMContext, api: UserApi) -> None:
        await state.clear()
        s, me = await api.get("/courier/statistics/"), await api.get("/courier/profile/")
        rating = f"{me['rating']} ⭐️" if me["rating"] else "hali yo'q"
        await message.answer(
            f"📊 <b>Statistika</b>\n\n✅ Yetkazildi: <b>{s['delivered']}</b>\n⚠️ Yetkazilmadi: <b>{s['failed']}</b>\n"
            f"💵 Olingan naqd pul: <b>{money(s['cash_collected'])}</b>\n⭐️ Reyting: <b>{rating}</b>",
        )

    @router.message(F.text == views.HELP)
    @router.message(Command("help"))
    async def help_(message: Message, state: FSMContext, api: UserApi) -> None:
        await state.clear()
        phone = (await api.get("/config/"))["support_phone"]
        await message.answer(f"{views.SHARE_LIVE}\n\n" + (f"☎️ Operator: {h(phone)}" if phone else "Savollar bo'yicha administratorga murojaat qiling."))

    return router


def _orders_router() -> Router:
    router = Router(name="orders")

    @router.callback_query(F.data.regexp(r"^offer:[ar]:" + UUID))
    async def answer_offer(callback: CallbackQuery, api: UserApi) -> None:
        _, action, offer_id = callback.data.split(":")
        if action == "r":
            await api.post(f"/courier/offers/{offer_id}/reject/")
            await callback.answer()
            await replace(callback, "✖️ Taklif rad etildi.")
            return
        orders = (await api.post(f"/courier/offers/{offer_id}/accept/"))["orders"]
        await callback.answer("Qabul qilindi!")
        await set_buttons(callback, None)
        for order in orders:
            await show_order(callback.message, order)

    @router.callback_query(F.data.regexp(r"^ord:(accept|pickup|start):" + UUID))
    async def simple_action(callback: CallbackQuery, api: UserApi) -> None:
        _, action, order_id = callback.data.split(":")
        path, done = SIMPLE_ACTIONS[action]
        order = await api.post(f"/courier/orders/{order_id}/{path}")
        await callback.answer(done)
        await replace(callback, *views.order_card(order))

    @router.callback_query(F.data.regexp(r"^ord:show:" + UUID))
    async def show(callback: CallbackQuery, api: UserApi) -> None:
        order = await api.get(f"/courier/orders/{callback.data.split(':')[2]}/")
        await callback.answer()
        await replace(callback, *views.order_card(order))

    @router.callback_query(F.data.regexp(r"^ord:reject:" + UUID))
    async def reject(callback: CallbackQuery, api: UserApi) -> None:
        await api.post(f"/courier/orders/{callback.data.split(':')[2]}/reject/")
        await callback.answer()
        await replace(callback, "✖️ Buyurtma rad etildi.")

    @router.callback_query(F.data.regexp(r"^ord:release:" + UUID))
    async def ask_release(callback: CallbackQuery) -> None:
        await callback.answer()
        await set_buttons(callback, views.confirm_release(callback.data.split(":")[2]))

    @router.callback_query(F.data.regexp(r"^ord:released:" + UUID))
    async def release(callback: CallbackQuery, api: UserApi) -> None:
        await api.post(f"/courier/orders/{callback.data.split(':')[2]}/release/", {"reason": "Kuryer botda qaytardi"})
        await callback.answer()
        await replace(callback, "↩️ Buyurtma boshqa kuryerga topshiriladi.")

    @router.callback_query(F.data.regexp(r"^ord:fail:" + UUID))
    async def ask_fail_reason(callback: CallbackQuery) -> None:
        await callback.answer()
        await set_buttons(callback, views.fail_keyboard(callback.data.split(":")[2]))

    @router.callback_query(F.data.regexp(r"^fail:[A-Z_]+:" + UUID))
    async def fail(callback: CallbackQuery, api: UserApi) -> None:
        _, reason, order_id = callback.data.split(":")
        order = await api.post(f"/courier/orders/{order_id}/fail/", {"reason": reason})
        await callback.answer()
        await replace(callback, f"⚠️ {h(order['order_number'])}: {views.FAIL_REASONS[reason]}.\nSuvni omborga qaytaring.")

    return router


def _delivery_router() -> Router:
    """Cash taken, then a note. Location and photo come in only when the settings ask for them.

    Nothing is sent to the server before the last step, so every answer can still be changed.
    """
    router = Router(name="delivery")

    async def ask_cash(message: Message, state: FSMContext) -> None:
        data = await state.get_data()
        if data["settlement"] is None:  # already paid
            await ask_note(message, state)
            return
        await state.set_state(Delivery.cash)
        await message.answer(views.cash_question(data["total"], data["settlement"]), reply_markup=views.cash_keyboard(data["settlement"]["due"]))

    async def ask_note(message: Message, state: FSMContext) -> None:
        data = await state.get_data()
        cash, photo = data.get("cash"), data["photo_required"]
        balance_after = Decimal(0) if cash is None else Decimal(data["settlement"]["balance"] or 0) + cash - Decimal(data["total"])
        await state.set_state(Delivery.note)
        await message.answer(
            views.note_question(cash, balance_after, photo), reply_markup=views.note_keyboard(cash is not None, photo),
        )

    async def finish(message: Message, state: FSMContext, api: UserApi, photo: bytes | None = None, note: str = "") -> None:
        data = await state.get_data()
        fields = {**data.get("point", {}), "captured_at": message.date.isoformat(), "capture_source": "telegram", "note": note[:500]}
        if data.get("cash") is not None:
            fields["cash_amount"] = data["cash"]
        files = {"photo": ("proof.jpg", photo, "image/jpeg")} if photo else {}
        result = await api.upload(f"/courier/orders/{data['order_id']}/complete/", fields, files)
        await state.clear()
        me = await api.get("/courier/profile/")
        if result["order"]["status"] == "DELIVERED":
            text = f"🎉 {h(result['order']['order_number'])} yetkazildi! Mijozga xabar berdik."
        else:
            distance = round(result["verification"]["distance_m"])
            text = f"🕵️ Manzildan {distance} m uzoqdasiz, shuning uchun administrator tekshiradi."
        await message.answer(text, reply_markup=views.menu(me["is_online"]))

    # "ord:cash" is the button on cards sent before cash became a part of this step.
    @router.callback_query(F.data.regexp(r"^ord:(deliver|cash):" + UUID))
    async def begin(callback: CallbackQuery, state: FSMContext, api: UserApi) -> None:
        order_id = callback.data.split(":")[2]
        order, config = await api.get(f"/courier/orders/{order_id}/"), await api.get("/config/")
        unpaid = order["payment_method"] == "CASH" and order["payment_status"] != "PAID"
        await state.set_data({
            "order_id": order_id, "total": order["total_amount"], "settlement": order["settlement"] if unpaid else None,
            "photo_required": config["delivery_photo_required"],
        })
        await callback.answer()
        if config["delivery_location_required"]:
            await state.set_state(Delivery.location)
            await callback.message.answer("📍 Mijoz manzilida turib, joylashuvni yuboring.", reply_markup=views.LOCATION_KEYBOARD)
        else:
            await ask_cash(callback.message, state)

    @router.message(StateFilter(Delivery), F.text == views.CANCEL)
    async def cancel(message: Message, state: FSMContext, api: UserApi) -> None:
        await state.clear()
        me = await api.get("/courier/profile/")
        await message.answer("Bekor qilindi. Buyurtma hali faol.", reply_markup=views.menu(me["is_online"]))

    @router.message(Delivery.location, F.location, ~F.forward_origin)
    async def location(message: Message, state: FSMContext) -> None:
        loc = message.location
        point = {"latitude": loc.latitude, "longitude": loc.longitude}
        if loc.horizontal_accuracy is not None:
            point["accuracy"] = loc.horizontal_accuracy
        await state.update_data(point=point)
        await ask_cash(message, state)

    @router.message(Delivery.location)
    async def need_location(message: Message) -> None:
        await message.answer("👇 «Joylashuvni yuborish» tugmasini bosing.", reply_markup=views.LOCATION_KEYBOARD)

    @router.message(Delivery.cash, ~F.location)
    async def cash(message: Message, state: FSMContext) -> None:
        amount = parse_money(message.text or "")
        if amount is None:
            await message.answer("Faqat summani yozing, masalan: 24000. Pul olmagan bo'lsangiz, 0 yozing.")
            return
        await state.update_data(cash=amount)
        await ask_note(message, state)

    @router.message(Delivery.note, F.text == views.CHANGE_CASH)
    async def change_cash(message: Message, state: FSMContext) -> None:
        await ask_cash(message, state)

    @router.message(Delivery.note, F.photo, ~F.forward_origin)
    async def photo(message: Message, state: FSMContext, api: UserApi, bot: Bot) -> None:
        buffer = await bot.download(message.photo[-1])
        await finish(message, state, api, buffer.read(), message.caption or "")

    @router.message(Delivery.note, ~F.location)
    async def note(message: Message, state: FSMContext, api: UserApi) -> None:
        data = await state.get_data()
        if data["photo_required"]:
            await message.answer("📷 Hozir olingan rasmni yuboring. Fayl yoki uzatilgan rasm qabul qilinmaydi.")
        elif not message.text:
            await message.answer("🗒 Izohni matn qilib yozing yoki tugmani bosing.")
        else:
            await finish(message, state, api, note="" if message.text == views.NO_NOTE else message.text)

    return router


def _location_router() -> Router:
    router = Router(name="live-location")

    @router.edited_message(F.location)
    async def live_update(message: Message, live: LiveLocations) -> None:
        loc = message.location
        until = message.date.timestamp() + loc.live_period if loc.live_period else None
        await live.update(message.from_user.id, loc, until)

    @router.message(F.location, ~F.forward_origin)
    async def shared(message: Message, live: LiveLocations) -> None:
        loc = message.location
        if not loc.live_period:
            await live.update(message.from_user.id, loc, None)
            await message.answer(f"📍 Joylashuv olindi, lekin u tez eskiradi.\n\n{views.SHARE_LIVE}")
            return
        await live.update(message.from_user.id, loc, message.date.timestamp() + loc.live_period)
        await message.answer("✅ Jonli joylashuv yoqildi. Yaqin buyurtmalarni shu yerga yuboramiz.")

    return router


def _fallback_router() -> Router:
    router = Router(name="fallback")

    @router.message(StateFilter(None))
    async def fallback(message: Message, api: UserApi) -> None:
        if not (await api.get("/bot/session/"))["linked"]:
            await message.answer("👋 Boshlash uchun /start ni bosing.")
            return
        me = await api.get("/courier/profile/")
        await message.answer("Pastdagi tugmalardan foydalaning 👇", reply_markup=views.menu(me["is_online"]))

    return router


def courier_routers(app_url: str = "") -> list[Router]:
    """``app_url`` may be empty in development; then the app button is left out."""
    texts = OnboardingTexts(
        welcome="🚚 <b>Volidam kuryer boti</b>\n\nKirish uchun administratorga bergan telefon raqamingizni ulashing.",
        code_sent="SMS orqali kod yubordik. Kodni shu yerga yozing.",
    )
    return [onboarding_router(texts, _show_home(app_url)), _shift_router(), _delivery_router(), _orders_router(), _location_router(), _fallback_router()]
