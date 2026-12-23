import json
import time
from urllib.parse import unquote_plus

import httpx
import pytest
from aiogram.types import Location

from volidam_bots.core.api import VolidamApi
from volidam_bots.core.format import parse_money
from volidam_bots.courier.live_location import MAX_SILENCE, LiveLocations

from .conftest import APP_URL, buttons, texts

OID = "3f0d5f0e-6c0b-4c38-9a53-0a5f6d0c1c11"
ORDER = f"/courier/orders/{OID}/"
PROFILE = {"is_online": True, "active_orders": 1, "rating": "4.80"}
POINT = {"latitude": 41.31, "longitude": 69.28, "horizontal_accuracy": 9}
PHOTO = [{"file_id": "a", "file_unique_id": "a", "width": 10, "height": 10}, {"file_id": "b", "file_unique_id": "b", "width": 90, "height": 90}]
FORWARD = {"forward_origin": {"type": "hidden_user", "sender_user_name": "X", "date": 1}}


def order(status="ACCEPTED", paid=False, **extra):
    return {
        "id": OID, "order_number": "VLDM-26-001", "status": status, "customer": {"full_name": "Ali", "phone": "+998901234567"},
        "delivery_address": {"full_address": "Amir Temur 1", "entrance": "2", "floor": "", "apartment": "14", "instructions": "Domofon <7>"},
        "destination": {"latitude": 41.3, "longitude": 69.2}, "items": [{"product_name": "Suv 19L", "quantity": 2}], "notes": "",
        "total_amount": "35000.00", "payment_method": "CASH", "payment_status": "PAID" if paid else "UNPAID", "delivery_review": "NONE",
        "settlement": {"collected": "35000.00" if paid else None, "balance": "0.00", "due": "0.00" if paid else "35000.00"},
        "customer_notes": [], "courier_note": "", **extra,
    }


def config(photo=False, location=False) -> dict:
    return {"support_phone": "", "delivery_photo_required": photo, "delivery_location_required": location}


def sent_form(backend) -> str:
    """The body of the last delivery: multipart with a photo, a plain form without one."""
    return unquote_plus(next(r for m, p, r in reversed(backend.requests) if p == f"{ORDER}complete/").content.decode(errors="replace"))


def actions(calls) -> list[str]:
    return [b.callback_data.split(":")[1] for b in buttons(calls) if getattr(b, "callback_data", None)]


@pytest.fixture(autouse=True)
def _defaults(backend):
    backend.routes |= {
        ("GET", "/courier/profile/"): PROFILE, ("GET", "/config/"): config(),
        ("GET", ORDER): order("ON_THE_WAY"),
        ("POST", "/courier/location/"): {},
    }


async def test_unknown_phone_gets_no_registration(courier, backend):
    backend.routes |= {("GET", "/bot/session/"): {"linked": False}, ("POST", "/bot/otp/request/"): (403, "COURIER_NOT_AUTHORIZED")}
    await courier.say("/start")
    calls = await courier.send(contact={"phone_number": "+998901234567", "first_name": "A", "user_id": 501})
    assert "ruxsat berilmagan" in texts(calls) and "kod yubordik" not in texts(calls)
    assert "pastdagi tugmani" in texts(await courier.say("123456"))
    assert not backend.called("POST", "/bot/register/")


async def test_accepting_an_offer_shows_the_order(courier, backend):
    path = f"/courier/offers/{OID}/accept/"
    backend.routes[("POST", path)] = {"orders": [order()]}
    calls = await courier.tap(f"offer:a:{OID}")
    text = texts(calls)
    assert "Amir Temur 1" in text and "kirish 2, xonadon 14" in text and "Domofon &lt;7&gt;" in text and "+998901234567" in text
    assert actions(calls) == ["pickup", "release"]
    backend.routes[("POST", path)] = (409, "ORDER_ALREADY_ASSIGNED")
    assert "boshqa kuryer oldi" in texts(await courier.tap(f"offer:a:{OID}"))


async def test_rejecting_an_offer(courier, backend):
    backend.routes[("POST", f"/courier/offers/{OID}/reject/")] = {}
    assert "rad etildi" in texts(await courier.tap(f"offer:r:{OID}"))


async def test_each_status_offers_only_the_next_step(courier, backend):
    for path, result, expected in (
        ("pickup", order("PICKED_UP"), ["start"]), ("start", order("ON_THE_WAY"), ["deliver", "fail"]),
    ):
        backend.routes[("POST", f"{ORDER}{path}/")] = result
        assert actions(await courier.tap(f"ord:{path}:{OID}")) == expected


async def test_card_shows_debt_and_earlier_notes(courier, backend):
    backend.routes[("GET", ORDER)] = order(
        "ON_THE_WAY", settlement={"collected": None, "balance": "-3000.00", "due": "38000.00"}, customer_notes=[{"text": "Iti bor <katta>"}],
    )
    text = texts(await courier.tap(f"ord:show:{OID}"))
    for part in ("Mijozdan olinadi: <b>38 000 so'm</b>", "Buyurtma: 35 000 so'm", "Qarz: <b>3 000 so'm</b>", "• Iti bor &lt;katta&gt;"):
        assert part in text


async def test_delivery_asks_only_for_cash_and_a_note(courier, backend):
    backend.routes[("POST", f"{ORDER}complete/")] = {"order": order("DELIVERED", True), "verification": {"distance_m": None}}
    calls = await courier.tap(f"ord:deliver:{OID}")
    assert "Qancha oldingiz" in texts(calls) and buttons(calls)[0].text == "35 000 so'm"
    assert "Faqat summani yozing" in texts(await courier.say("hammasini"))
    assert "qarzi: <b>3 000 so'm</b>" in texts(await courier.say("32 ming"))
    await courier.say("✏️ Summani o'zgartirish")
    assert "ortiqcha puli: <b>2 000 so'm</b>" in texts(await courier.say("37.000"))
    assert not backend.called("POST", f"{ORDER}complete/")
    assert "yetkazildi" in texts(await courier.say("Qo'shniga berdim"))
    form = sent_form(backend)
    assert "37000" in form and "Qo'shniga berdim" in form and "latitude" not in form


async def test_usual_delivery_is_two_taps_even_from_an_old_card(courier, backend):
    backend.routes[("POST", f"{ORDER}complete/")] = {"order": order("DELIVERED", True), "verification": {"distance_m": None}}
    await courier.tap(f"ord:cash:{OID}")
    calls = await courier.say("35 000 so'm")
    assert "qarzi" not in texts(calls)
    assert "yetkazildi" in texts(await courier.say("✅ Izohsiz yakunlash"))
    assert "35000" in sent_form(backend) and "Izohsiz" not in sent_form(backend)


@pytest.mark.parametrize(("text", "amount"), [
    ("24000", 24000), ("24 000 so'm", 24000), ("24.000", 24000), ("24ming", 24000), ("0", 0), ("1 200 000", 1200000),
    ("24000.50", None), ("-5", None), ("24 000 berdi", None), ("", None),
])
def test_sums_as_people_type_them(text, amount):
    assert parse_money(text) == amount


async def test_paid_order_asks_no_cash(courier, backend):
    backend.routes[("GET", ORDER)] = order("ON_THE_WAY", True, payment_method="CLICK")
    backend.routes[("POST", f"{ORDER}complete/")] = {"order": order("DELIVERED", True), "verification": {"distance_m": None}}
    calls = await courier.tap(f"ord:deliver:{OID}")
    assert "izoh yozing" in texts(calls) and "o'zgartirish" not in " ".join(b.text for b in buttons(calls))
    await courier.say("✅ Izohsiz yakunlash")
    assert "cash_amount" not in sent_form(backend)


async def test_delivery_with_location_and_photo_when_required(courier, backend):
    backend.routes[("GET", "/config/")] = config(photo=True, location=True)
    backend.routes[("POST", f"{ORDER}complete/")] = {"order": order("DELIVERED", True), "verification": {"distance_m": 12}}
    calls = await courier.tap(f"ord:deliver:{OID}")
    assert buttons(calls)[0].request_location
    assert "tugmasini bosing" in texts(await courier.say("yetkazdim"))
    assert "tugmasini bosing" in texts(await courier.send(location=POINT, **FORWARD))
    assert "Qancha oldingiz" in texts(await courier.send(location=POINT))
    assert "rasmga olib" in texts(await courier.say("35000"))
    assert "qabul qilinmaydi" in texts(await courier.send(photo=PHOTO, **FORWARD))
    calls = await courier.send(photo=PHOTO, caption="Qo'shniga berdim")
    assert "yetkazildi" in texts(calls)
    for part in ("jpeg-bytes", "41.31", "telegram", "Qo'shniga berdim"):
        assert part in sent_form(backend)
    assert next(c.file_id for c in calls if hasattr(c, "file_id")) == "b"  # the largest size


async def test_failed_upload_keeps_the_step_for_another_photo(courier, backend):
    backend.routes[("GET", "/config/")] = config(photo=True, location=True)
    backend.routes[("POST", f"{ORDER}complete/")] = [(400, "DUPLICATE_PHOTO"), {"order": order("ON_THE_WAY", True), "verification": {"distance_m": 800.4}}]
    await courier.tap(f"ord:deliver:{OID}")
    await courier.send(location=POINT)
    await courier.say("35000")
    assert "Yangi rasm oling" in texts(await courier.send(photo=PHOTO))
    assert "800 m" in texts(await courier.send(photo=PHOTO))


async def test_delivery_can_be_cancelled(courier, backend):
    await courier.tap(f"ord:deliver:{OID}")
    assert "Bekor qilindi" in texts(await courier.say("⬅️ Bekor qilish"))
    assert not backend.called("POST", f"{ORDER}complete/")


async def test_failure_and_release_ask_first(courier, backend):
    calls = await courier.tap(f"ord:fail:{OID}")
    reasons = [b.callback_data for b in buttons(calls)]
    assert len(reasons) == 6 and all(len(r.encode()) <= 64 for r in reasons)
    backend.routes[("POST", f"{ORDER}fail/")] = order("FAILED_DELIVERY")
    assert "Mijoz topilmadi" in texts(await courier.tap(f"fail:CUSTOMER_NOT_FOUND:{OID}"))
    assert "released" in actions(await courier.tap(f"ord:release:{OID}"))
    assert not backend.called("POST", f"{ORDER}release/")
    backend.routes[("POST", f"{ORDER}release/")] = {}
    await courier.tap(f"ord:released:{OID}")
    assert backend.called("POST", f"{ORDER}release/") == 1


async def test_shift_and_live_location(courier, backend, store):
    backend.routes |= {("POST", "/courier/online/"): PROFILE, ("POST", "/courier/offline/"): PROFILE}
    assert "Jonli joylashuvni ulashing" in texts(await courier.say("🟢 Ishni boshlash"))
    assert "yoqildi" in texts(await courier.send(location=POINT | {"live_period": 28800}))
    assert await courier.edit(location=POINT | {"live_period": 28800, "latitude": 41.4}) == []  # no chat noise
    assert backend.body("POST", "/courier/location/") == {"latitude": 41.4, "longitude": 69.28, "accuracy": 9.0}
    assert "501" in store.data
    calls = await courier.say("🔴 Ishni tugatish")
    assert "1 ta faol buyurtma" in texts(calls) and not store.data


async def test_live_location_is_repeated_but_not_forever(backend, store):
    clock = [time.time()]
    live = LiveLocations(VolidamApi("http://b/api/v1", "s", httpx.MockTransport(backend)), store, now=lambda: clock[0])
    await live.update(501, Location(latitude=41.3, longitude=69.2), clock[0] + 28800)
    await live.repeat_once()
    assert backend.called("POST", "/courier/location/") == 2
    clock[0] += MAX_SILENCE + 1  # the phone went silent
    await live.repeat_once()
    assert backend.called("POST", "/courier/location/") == 2 and not store.data
    store.data["501"] = json.dumps({"point": {}, "until": clock[0] + 100})
    backend.routes[("POST", "/courier/location/")] = (409, "COURIER_OFFLINE")
    await live.repeat_once()
    assert not store.data


async def test_statistics(courier, backend):
    backend.routes[("GET", "/courier/statistics/")] = {"delivered": 7, "failed": 1, "cash_collected": "120000"}
    text = texts(await courier.say("📊 Statistika"))
    assert "120 000 so'm" in text and "4.80" in text


async def test_start_offers_the_app(courier, backend):
    backend.routes[("GET", "/bot/session/")] = {"linked": True, "user": {"full_name": "Jasur"}}
    calls = await courier.say("/start")
    assert [b.web_app.url for b in buttons(calls) if getattr(b, "web_app", None)] == [APP_URL]
