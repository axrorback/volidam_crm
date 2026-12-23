import pytest
from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator

from apps.authentication.services import DeviceInfo, issue_tokens

from .conftest import NEAR_HOME, place_order

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.asyncio]


def _app():
    from config.asgi import application

    return application


async def _token(user):
    return (await sync_to_async(issue_tokens)(user, DeviceInfo()))["access"]


async def test_rejects_anonymous():
    comm = WebsocketCommunicator(_app(), "/ws/notifications/")
    connected, code = await comm.connect()
    assert not connected and code == 4401


async def test_order_tracking_owner_only(customer, other_customer, address, product, sys_settings):
    order = await sync_to_async(place_order)(customer, address, product)
    comm = WebsocketCommunicator(_app(), f"/ws/orders/{order.id}/tracking/?token={await _token(customer)}")
    connected, _ = await comm.connect()
    assert connected
    snap = await comm.receive_json_from()
    assert snap["type"] == "tracking.snapshot" and snap["payload"]["order_number"] == order.order_number
    await comm.send_json_to({"type": "ping"})
    assert (await comm.receive_json_from())["type"] == "pong"
    await comm.disconnect()
    intruder = WebsocketCommunicator(_app(), f"/ws/orders/{order.id}/tracking/?token={await _token(other_customer)}")
    connected, code = await intruder.connect()
    assert not connected and code == 4403


async def test_courier_location_over_websocket(courier, customer):
    comm = WebsocketCommunicator(_app(), f"/ws/courier/location/?token={await _token(courier)}")
    connected, _ = await comm.connect()
    assert connected
    assert (await comm.receive_json_from())["type"] == "offers.snapshot"
    await comm.send_json_to({"type": "location.update", "latitude": NEAR_HOME[0], "longitude": NEAR_HOME[1], "accuracy": 6})
    assert (await comm.receive_json_from())["type"] == "location.ack"
    await comm.send_json_to({"type": "location.update", "latitude": 999, "longitude": 1})
    assert (await comm.receive_json_from())["payload"]["code"] == "LOCATION_REJECTED"
    await comm.disconnect()
    cust = WebsocketCommunicator(_app(), f"/ws/courier/?token={await _token(customer)}")
    connected, code = await cust.connect()
    assert not connected and code == 4403


async def test_support_chat_realtime(customer, operator_user):
    from apps.support.services import start_conversation

    conv = await sync_to_async(start_conversation)(customer, subject="Savol", body="Salom")
    op = WebsocketCommunicator(_app(), f"/ws/support/{conv.id}/?token={await _token(operator_user)}")
    cu = WebsocketCommunicator(_app(), f"/ws/support/{conv.id}/?token={await _token(customer)}")
    assert (await op.connect())[0] and (await cu.connect())[0]
    await op.send_json_to({"type": "message.send", "body": "Assalomu alaykum, yordam beraman", "client_id": "x1"})
    events = [await cu.receive_json_from(timeout=3) for _ in range(1)]
    assert events[0]["type"] == "support.message" and events[0]["payload"]["sender_role"] == "OPERATOR"
    await cu.send_json_to({"type": "typing"})
    got = await op.receive_json_from(timeout=3)
    while got["type"] != "support.typing":
        got = await op.receive_json_from(timeout=3)
    assert got["payload"]["role"] == "CUSTOMER"
    await op.disconnect()
    await cu.disconnect()


async def test_admin_live_requires_admin(admin_user, operator_user):
    comm = WebsocketCommunicator(_app(), f"/ws/admin/live/?token={await _token(admin_user)}")
    assert (await comm.connect())[0]
    assert (await comm.receive_json_from())["type"] == "live.snapshot"
    await comm.disconnect()
    op = WebsocketCommunicator(_app(), f"/ws/admin/live/?token={await _token(operator_user)}")
    assert not (await op.connect())[0]
    q = WebsocketCommunicator(_app(), f"/ws/support/operator/?token={await _token(operator_user)}")
    assert (await q.connect())[0]
    await q.disconnect()


async def test_rejects_foreign_browser_origin(customer, settings):
    comm = WebsocketCommunicator(_app(), f"/ws/notifications/?token={await _token(customer)}", headers=[(b"origin", b"https://evil.example")])
    connected, _ = await comm.connect()
    assert not connected


async def test_courier_app_connects_from_the_mini_app_domain(courier, settings):
    """The browser sends the page's origin, and the token goes in the subprotocol to stay out of URLs and logs."""
    protocol = f"bearer.{await _token(courier)}"
    comm = WebsocketCommunicator(_app(), "/ws/courier/", headers=[(b"origin", settings.MINI_APP_URL.encode())], subprotocols=[protocol])
    assert await comm.connect() == (True, protocol)
    assert (await comm.receive_json_from())["type"] == "offers.snapshot"
    await comm.disconnect()
