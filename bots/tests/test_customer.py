import pytest

from .conftest import APP_URL, buttons, texts

SESSION, REQUEST, VERIFY, REGISTER = "/bot/session/", "/bot/otp/request/", "/bot/otp/verify/", "/bot/register/"
ALI = {"id": "u1", "full_name": "Ali <Valiyev>", "phone": "+998901234567"}
ORDER = "3f0d5f0e-6c0b-4c38-9a53-0a5f6d0c1c11"
CONTACT = {"phone_number": "998901234567", "first_name": "Ali", "user_id": 501}


async def reach_code_step(customer, backend):
    backend.routes[("GET", SESSION)] = {"linked": False}
    backend.routes[("POST", REQUEST)] = {"challenge_id": "c"}
    await customer.say("/start")
    return await customer.send(contact=CONTACT)


async def test_new_customer_onboarding(customer, backend):
    backend.routes[("GET", SESSION)] = {"linked": False}
    backend.routes[("POST", REQUEST)] = {"challenge_id": "c"}
    calls = await customer.say("/start")
    assert buttons(calls)[0].request_contact
    await customer.send(contact=CONTACT)
    assert backend.body("POST", REQUEST) == {"phone": "+998901234567"}

    backend.routes[("POST", VERIFY)] = {"status": "registration_required", "registration_token": "tok"}
    calls = await customer.say("kod: 123 456")
    assert backend.body("POST", VERIFY) == {"phone": "+998901234567", "code": "123456", "username": "ali"}
    assert buttons(calls)[0].text == "Ali Valiyev"  # the name can be confirmed with one tap

    backend.routes[("POST", REGISTER)] = {"status": "linked", "user": ALI}
    calls = await customer.say("Ali   Valiyev")
    assert backend.body("POST", REGISTER)["full_name"] == "Ali Valiyev"
    assert "Ali &lt;Valiyev&gt;" in texts(calls)
    assert any(b.web_app and b.web_app.url == f"{APP_URL}/" for b in buttons(calls) if hasattr(b, "callback_data"))


async def test_existing_customer_skips_registration(customer, backend):
    await reach_code_step(customer, backend)
    backend.routes[("POST", VERIFY)] = {"status": "linked", "user": ALI}
    assert "Assalomu alaykum" in texts(await customer.say("123456"))
    assert not backend.called("POST", REGISTER)


async def test_linked_customer_goes_straight_home(customer, backend):
    backend.routes[("GET", SESSION)] = {"linked": True, "user": ALI}
    calls = await customer.say("/start")
    assert "Assalomu alaykum" in texts(calls) and not any(getattr(b, "request_contact", None) for b in buttons(calls))


async def test_someone_elses_contact_is_refused(customer, backend):
    backend.routes[("GET", SESSION)] = {"linked": False}
    await customer.say("/start")
    for contact in (CONTACT | {"user_id": 999}, {"phone_number": "998901234567", "first_name": "X"}):
        assert "o'zingizning raqamingizni" in texts(await customer.send(contact=contact))
    assert not backend.called("POST", REQUEST)


@pytest.mark.parametrize(("error", "text"), [((403, "WRONG_APPLICATION"), "xodim yoki kuryer"), ((503, "SMS_NOT_SENT"), "SMS yuborib bo'lmadi")])
async def test_no_code_is_promised_when_none_was_sent(customer, backend, error, text):
    backend.routes |= {("GET", SESSION): {"linked": False}, ("POST", REQUEST): error}
    await customer.say("/start")
    answer = texts(await customer.send(contact=CONTACT))
    assert text in answer and "kod yubordik" not in answer


async def test_wrong_code_keeps_the_step_and_offers_help(customer, backend):
    await reach_code_step(customer, backend)
    backend.routes[("POST", VERIFY)] = [(400, "INVALID_OTP"), (400, "OTP_EXPIRED"), {"status": "linked", "user": ALI}]
    calls = await customer.say("000000")
    assert "Kod noto'g'ri" in texts(calls) and {b.callback_data for b in buttons(calls)} == {"otp:resend", "otp:phone"}
    assert "muddati tugadi" in texts(await customer.say("000000"))
    assert "raqamli kodni" in texts(await customer.say("salom"))
    assert "Assalomu alaykum" in texts(await customer.say("123456"))


async def test_restart_during_cooldown_still_accepts_the_sent_code(customer, backend):
    backend.routes[("GET", SESSION)] = {"linked": False}
    backend.routes[("POST", REQUEST)] = (429, "OTP_COOLDOWN", {"retry_after": 40})
    await customer.say("/start")
    assert "hozirgina yuborilgan" in texts(await customer.send(contact=CONTACT))
    assert "40 soniyadan keyin" in texts(await customer.tap("otp:resend"))
    backend.routes[("POST", VERIFY)] = {"status": "linked", "user": ALI}
    assert "Assalomu alaykum" in texts(await customer.say("123456"))


async def test_orders_list_links_to_the_app(customer, backend):
    row = {"id": ORDER, "order_number": "VLDM-26-001", "status": "ON_THE_WAY", "total_amount": "35000.00"}
    backend.routes[("GET", "/orders/")] = {"results": [row]}
    calls = await customer.say("📦 Buyurtmalarim")
    assert "VLDM-26-001" in texts(calls) and "35 000 so'm" in texts(calls) and "Yo'lda" in texts(calls)
    assert buttons(calls)[0].web_app.url == f"{APP_URL}/orders/{ORDER}"
    backend.routes[("GET", "/orders/")] = {"results": []}
    assert "Hali buyurtmangiz yo'q" in texts(await customer.say("/orders"))


@pytest.mark.parametrize("old", [False, True])
async def test_rating_with_comment(customer, backend, old):
    path = f"/orders/{ORDER}/rating/"
    backend.routes[("POST", path)] = {"stars": 2}
    assert "yaxshilashimiz" in texts(await customer.tap(f"rate:2:{ORDER}", old=old))
    assert backend.body("POST", path) == {"stars": 2}
    await customer.say("Kech keldi")
    assert backend.body("POST", path) == {"stars": 2, "comment": "Kech keldi"}


async def test_rating_comment_can_be_skipped_or_interrupted(customer, backend):
    path = f"/orders/{ORDER}/rating/"
    backend.routes |= {("POST", path): {"stars": 5}, ("GET", "/orders/"): {"results": []}, ("GET", SESSION): {"linked": True, "user": ALI}}
    await customer.tap(f"rate:5:{ORDER}")
    await customer.tap("rate:skip")
    await customer.say("oddiy xabar")
    await customer.tap(f"rate:5:{ORDER}")
    await customer.say("📦 Buyurtmalarim")  # a menu button is not a review
    await customer.say("oddiy xabar")
    assert all("comment" not in r.content.decode() for m, p, r in backend.requests if p == path)


async def test_errors_never_end_in_silence(customer, backend):
    backend.routes[("GET", SESSION)] = (500, "INTERNAL_ERROR")
    assert "Nimadir xato ketdi" in texts(await customer.say("/start"))
    backend.routes[("GET", "/orders/")] = (401, "TELEGRAM_NOT_LINKED")
    assert "/start" in texts(await customer.say("/orders"))
    calls = await customer.tap(f"rate:5:{ORDER}")
    assert calls[-1].show_alert


async def test_bot_identifies_itself_and_the_user(customer, backend):
    await customer.say("/start")
    headers = backend.requests[0][2].headers
    assert headers["X-Bot-Secret"] == "secret" and headers["X-Telegram-User"] == "501"


@pytest.mark.parametrize(("balance", "expected"), [("-3000.00", "Qarz: <b>3 000 so'm</b>"), ("1500.00", "Ortiqcha to'lov: <b>1 500 so'm</b>"), ("0.00", None)])
async def test_profile_shows_the_balance(customer, backend, balance, expected):
    backend.routes[("GET", "/customers/me/")] = {"full_name": "Ali", "phone": "+998901234567", "completed_orders": 3, "addresses": [], "balance": balance}
    text = texts(await customer.say("👤 Profilim"))
    assert expected in text if expected else "Keyingi naqd" not in text
