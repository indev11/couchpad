import asyncio
import json

import pytest
from yarl import URL

from pcremote import server
from pcremote.auth import DeviceStore, PairingState
from pcremote.config import Config
from pcremote.server import make_app


class FakeBackend:
    def __init__(self, text_raises=False):
        self.calls = []
        self.text_raises = text_raises

    def move_by(self, dx, dy): self.calls.append(("move_by", dx, dy))
    def button(self, b, s): self.calls.append(("button", b, s))
    def wheel(self, dy, dx=0): self.calls.append(("wheel", dx, "x") if dx else ("wheel", dy))
    def key(self, k, m): self.calls.append(("key", k, tuple(m)))
    def media(self, a): self.calls.append(("media", a))
    def release_all(self): self.calls.append(("release_all",))

    def text(self, s):
        if self.text_raises:
            raise UnicodeEncodeError("utf-8", s, 0, 1, "surrogate")
        self.calls.append(("text", s))

    def acts(self):
        return [c for c in self.calls if c[0] != "release_all"]


@pytest.fixture
def env(tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<h1>hi</h1>")
    (tmp_path / "secret.txt").write_text("SECRET")
    return dict(backend=FakeBackend(), store=DeviceStore(tmp_path / "d.json"),
                pairing=PairingState(), web=web)


@pytest.fixture
async def client(aiohttp_client, env):
    app = make_app(Config(), env["backend"], env["store"], env["pairing"], env["web"])
    return await aiohttp_client(app)


async def pair(client, env, name="phone"):
    ws = await client.ws_connect("/ws")
    await ws.send_json({"t": "pair", "pin": env["pairing"].pin, "name": name})
    r = await ws.receive_json()
    assert r["t"] == "ok"
    return ws, r["token"]


async def closed(ws):
    return (await ws.receive(timeout=2)).type.name in ("CLOSE", "CLOSING", "CLOSED")


async def test_unauthenticated_move_does_nothing(client, env):
    ws = await client.ws_connect("/ws")
    await ws.send_json({"t": "move", "dx": 5, "dy": 5})
    assert (await ws.receive_json()) == {"t": "err", "reason": "auth_required"}
    assert await closed(ws)
    assert env["backend"].acts() == []


async def test_pair_with_correct_pin_returns_token(client, env):
    ws, tok = await pair(client, env)
    assert env["store"].verify(tok)


async def test_hello_with_token_ok(client, env):
    _, tok = await pair(client, env)
    ws = await client.ws_connect("/ws")
    await ws.send_json({"t": "hello", "token": tok})
    reply = await ws.receive_json()
    assert reply.pop("name").endswith(".local")
    assert reply == {"t": "ok", "token": tok, "gain": Config().gain, "accel": Config().accel, "features": []}


async def test_hello_bad_token_err(client, env):
    ws = await client.ws_connect("/ws")
    await ws.send_json({"t": "hello", "token": "nope"})
    assert await ws.receive_json() == {"t": "err", "reason": "bad_token"}
    assert await closed(ws)


async def test_lockout_after_five_wrong_pins(client, env):
    reasons = []
    for _ in range(6):
        ws = await client.ws_connect("/ws")
        await ws.send_json({"t": "pair", "pin": "x", "name": "a"})
        reasons.append((await ws.receive_json())["reason"])
    assert reasons == ["wrong_pin"] * 5 + ["locked"]


async def test_move_goes_through_curve(client, env):
    ws, _ = await pair(client, env)
    await ws.send_json({"t": "move", "dx": 10, "dy": 0})
    await asyncio.sleep(0.2)
    m = [c for c in env["backend"].calls if c[0] == "move_by"]
    assert len(m) == 1 and all(isinstance(v, int) for v in m[0][1:])


async def test_dispatch_mapping(client, env):
    ws, _ = await pair(client, env)
    for msg in ({"t": "click", "button": "left"}, {"t": "scroll", "dy": 2.6}, {"t": "scroll", "dx": -2},
                {"t": "text", "s": "hi"}, {"t": "media", "action": "mute"}):
        await ws.send_json(msg)
    await asyncio.sleep(0.2)
    assert env["backend"].acts() == [
        ("button", "left", "down"), ("button", "left", "up"),
        ("wheel", 3), ("wheel", -2, "x"), ("text", "hi"), ("media", "mute")]


async def test_settings_update_curve(client, env):
    ws, _ = await pair(client, env)
    # invalid values are ignored, out-of-range clamped, then a valid one applies
    await ws.send_json({"t": "settings", "gain": True, "accel": "x"})
    await ws.send_json({"t": "settings", "gain": 99, "accel": 9})
    await ws.send_json({"t": "settings", "gain": 2.0, "accel": 0})
    await ws.send_json({"t": "move", "dx": 10, "dy": 0})
    await asyncio.sleep(0.2)
    assert ("move_by", 20, 0) in env["backend"].calls


async def test_settings_clamped(client, env):
    ws, _ = await pair(client, env)
    await ws.send_json({"t": "settings", "gain": 99, "accel": 0})
    await ws.send_json({"t": "move", "dx": 10, "dy": 0})
    await asyncio.sleep(0.2)
    assert ("move_by", 50, 0) in env["backend"].calls


async def test_button_held_is_released_on_disconnect(client, env):
    ws, _ = await pair(client, env)
    await ws.send_json({"t": "button", "button": "left", "state": "down"})
    await asyncio.sleep(0.1)
    await ws.close()
    await asyncio.sleep(0.2)
    assert ("release_all",) in env["backend"].calls


async def test_no_release_all_for_unauthenticated_socket(client, env):
    ws = await client.ws_connect("/ws")
    await ws.send_json({"t": "hello", "token": "bad"})
    await closed(ws)
    await asyncio.sleep(0.1)
    assert ("release_all",) not in env["backend"].calls


async def test_garbage_messages_do_not_close_socket(client, env):
    ws, _ = await pair(client, env)
    for raw in ("not json", json.dumps({"t": "bogus"}), json.dumps({"t": "move"}),
                json.dumps({"t": "move", "dx": "x", "dy": 1}), "[" * 60000, "[]", "7"):
        await ws.send_str(raw)
    await ws.send_json({"t": "key", "key": "a", "mods": []})
    await asyncio.sleep(0.3)
    assert not ws.closed
    assert env["backend"].acts() == [("key", "a", ())]


async def test_backend_exception_does_not_close_socket(client, env):
    env["backend"].text_raises = True
    ws, _ = await pair(client, env)
    await ws.send_str('{"t":"text","s":"\\ud800"}')
    await ws.send_json({"t": "key", "key": "a", "mods": []})
    await asyncio.sleep(0.2)
    assert not ws.closed
    assert ("key", "a", ()) in env["backend"].calls


async def test_revoked_token_closes_live_socket_and_blocks_reconnect(client, env):
    ws, tok = await pair(client, env)
    env["store"].revoke(env["store"].list()[0].id)
    await ws.send_json({"t": "move", "dx": 1, "dy": 1})
    assert await ws.receive_json() == {"t": "err", "reason": "revoked"}
    assert await closed(ws)
    assert env["backend"].acts() == []
    ws2 = await client.ws_connect("/ws")
    await ws2.send_json({"t": "hello", "token": tok})
    assert (await ws2.receive_json())["reason"] == "bad_token"


async def test_two_phones_connected_at_once(client, env):
    a, _ = await pair(client, env, "a")
    b, _ = await pair(client, env, "b")
    await a.send_json({"t": "click", "button": "left"})
    await b.send_json({"t": "click", "button": "right"})
    await asyncio.sleep(0.2)
    acts = env["backend"].acts()
    assert ("button", "left", "up") in acts and ("button", "right", "up") in acts


async def test_devices_list_has_no_tokens(client, env):
    ws, tok = await pair(client, env, "my\x00ph\x07one" + "x" * 100)
    await ws.send_json({"t": "devices"})
    r = await ws.receive_json()
    assert r["t"] == "devices" and len(r["list"]) == 1
    assert set(r["list"][0]) == {"name", "added", "seen"}
    assert len(r["list"][0]["name"]) == 40 and "\x00" not in r["list"][0]["name"]
    assert tok not in json.dumps(r)


async def test_auth_timeout(client, env, monkeypatch):
    monkeypatch.setattr(server, "AUTH_TIMEOUT", 0.2)
    ws = await client.ws_connect("/ws")
    assert await closed(ws)
    await asyncio.sleep(0.1)
    assert ("release_all",) not in env["backend"].calls


async def test_oversized_message_closes(client, env):
    ws, _ = await pair(client, env)
    await ws.send_str("x" * 70000)
    assert await closed(ws)


async def test_static_and_no_traversal(client, env):
    r = await client.get("/")
    assert r.status == 200 and "hi" in await r.text()
    for p in ("/../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt"):
        r = await client.get(URL(p, encoded=True))
        assert "SECRET" not in await r.text()


async def test_binary_first_frame_gets_auth_required(client, env):
    ws = await client.ws_connect("/ws")
    await ws.send_bytes(b"\x00\x01")
    assert await ws.receive_json() == {"t": "err", "reason": "auth_required"}
    assert await closed(ws)
    assert env["backend"].acts() == []


async def test_silent_peer_is_dropped_and_released(aiohttp_client, env, monkeypatch):
    monkeypatch.setattr(server, "HEARTBEAT", 0.2)
    app = make_app(Config(), env["backend"], env["store"], env["pairing"], env["web"])
    c = await aiohttp_client(app)
    # autoping=False and never reading: client does not answer server pings
    ws = await c.ws_connect("/ws", autoping=False)
    await ws.send_json({"t": "pair", "pin": env["pairing"].pin, "name": "p"})
    await ws.receive_json()
    await ws.send_json({"t": "button", "button": "left", "state": "down"})
    await asyncio.sleep(1.0)
    assert ("release_all",) in env["backend"].calls


async def test_ok_replies_carry_cfg_gain_and_accel(aiohttp_client, env):
    cfg = Config(gain=2.5, accel=0.1)
    c = await aiohttp_client(make_app(cfg, env["backend"], env["store"], env["pairing"], env["web"]))
    ws = await c.ws_connect("/ws")
    await ws.send_json({"t": "pair", "pin": env["pairing"].pin, "name": "p"})
    r = await ws.receive_json()
    assert (r["gain"], r["accel"]) == (2.5, 0.1)
    ws2 = await c.ws_connect("/ws")
    await ws2.send_json({"t": "hello", "token": r["token"]})
    r2 = await ws2.receive_json()
    assert (r2["gain"], r2["accel"]) == (2.5, 0.1)


async def test_cfg_gain_applies_without_settings_message(aiohttp_client, env):
    cfg = Config(gain=2.0, accel=0.0)
    c = await aiohttp_client(make_app(cfg, env["backend"], env["store"], env["pairing"], env["web"]))
    ws, _ = await pair(c, env)
    await ws.send_json({"t": "move", "dx": 10, "dy": 0})
    await asyncio.sleep(0.2)
    assert ("move_by", 20, 0) in env["backend"].calls


async def test_pairing_disabled_reply_then_close(aiohttp_client, env):
    env["pairing"] = PairingState(clock=lambda: 0.0, max_total_failures=2, max_failures=1, lockout_seconds=0)
    c = await aiohttp_client(make_app(Config(), env["backend"], env["store"], env["pairing"], env["web"]))
    for _ in range(2):
        ws = await c.ws_connect("/ws")
        await ws.send_json({"t": "pair", "pin": "x", "name": "a"})
        await ws.receive_json()
    ws = await c.ws_connect("/ws")
    await ws.send_json({"t": "pair", "pin": env["pairing"]._pin, "name": "a"})  # even the right PIN
    assert await ws.receive_json() == {"t": "err", "reason": "pairing_disabled"}
    assert await closed(ws)


async def test_cross_origin_ws_rejected_403(client, env):
    import aiohttp
    with pytest.raises(aiohttp.WSServerHandshakeError) as e:
        await client.ws_connect("/ws", headers={"Origin": "http://evil.example"})
    assert e.value.status == 403


async def test_same_origin_ws_allowed(client, env):
    host = f"{client.host}:{client.port}"
    ws = await client.ws_connect("/ws", headers={"Origin": f"http://{host}"})
    await ws.send_json({"t": "pair", "pin": env["pairing"].pin, "name": "p"})
    assert (await ws.receive_json())["t"] == "ok"


async def test_garbage_origin_rejected(client):
    import aiohttp
    with pytest.raises(aiohttp.WSServerHandshakeError) as e:
        await client.ws_connect("/ws", headers={"Origin": "null"})
    assert e.value.status == 403


# ---- /ws Host check (M1) and socket bookkeeping (M5) ----

@pytest.mark.parametrize("host,ok", [("192.168.1.5:8765", True), ("[fe80::1]:8765", True), ("localhost:8765", True),
                                     ("MyPC:8765", True), ("mypc.local:8765", True), ("evil.example:8765", False),
                                     ("mypc.evil.example", False), ("", False), ("mypc.local.evil", False)])
def test_ws_host_check(host, ok):
    from pcremote import netinfo
    assert netinfo.host_ok(host, own="MyPC") is ok


async def test_ws_refuses_rebinding_host(client, env):
    import aiohttp
    with pytest.raises(aiohttp.WSServerHandshakeError) as e:
        await client.ws_connect("/ws", headers={"Host": "evil.example"})
    assert e.value.status == 403
    from pcremote import netinfo
    ws = await client.ws_connect("/ws", headers={"Host": netinfo.hostname() + ".local"})
    await ws.close()


async def test_release_all_runs_even_if_device_lookup_fails(client, env, monkeypatch):
    def boom(tok):
        raise OSError("devices.json unreadable")
    monkeypatch.setattr(env["store"], "verify", boom)  # pairing uses add(), so the failure hits after auth
    ws = await client.ws_connect("/ws")
    await ws.send_json({"t": "pair", "pin": env["pairing"].pin, "name": "p"})
    assert (await ws.receive_json())["t"] == "ok"
    assert await closed(ws)
    await asyncio.sleep(0.05)
    assert ("release_all",) in env["backend"].calls


async def test_ping_gets_pong(client, env):
    ws, _ = await pair(client, env)
    await ws.send_json({"t": "ping"})
    assert await ws.receive_json(timeout=2) == {"t": "pong"}


@pytest.mark.parametrize("origin", ["capacitor://localhost", "http://localhost"])
async def test_installed_app_origins_are_allowed_but_still_need_pairing(client, env, origin):
    ws = await client.ws_connect("/ws", headers={"Origin": origin})
    await ws.send_json({"t": "hello", "token": "nope"})
    assert await ws.receive_json() == {"t": "err", "reason": "bad_token"}


@pytest.mark.parametrize("origin", ["capacitor://evil", "http://localhost.evil.example", "https://localhost:1234"])
async def test_lookalike_app_origins_are_refused(client, env, origin):
    import aiohttp
    with pytest.raises(aiohttp.WSServerHandshakeError):
        await client.ws_connect("/ws", headers={"Origin": origin})


async def test_ok_reply_names_the_pc(client, env):
    ws = await client.ws_connect("/ws")
    await ws.send_json({"t": "pair", "pin": env["pairing"].pin, "name": "p"})
    assert (await ws.receive_json())["name"].endswith(".local")


async def test_awake_while_connected_and_lock_reported(aiohttp_client, env):
    awake, state = [], {"locked": True}
    app = make_app(Config(), env["backend"], env["store"], env["pairing"], env["web"],
                   keep_awake=awake.append, is_locked=lambda: state["locked"], admin_in_front=lambda: True)
    ws, _ = await pair(await aiohttp_client(app), env)
    await ws.send_json({"t": "ping"})
    assert await ws.receive_json() == {"t": "pong", "locked": True}
    state["locked"] = False
    await ws.send_json({"t": "ping"})
    assert await ws.receive_json() == {"t": "pong", "admin": True}
    assert awake == [True]
    await ws.close()
    await asyncio.sleep(0.2)
    assert awake == [True, False]


async def test_deck_state_and_key_pictures(aiohttp_client, env, tmp_path):
    import base64, io
    from PIL import Image
    from pcremote.macros import MacroStore
    app = make_app(Config(), env["backend"], env["store"], env["pairing"], env["web"], MacroStore(tmp_path / "macros.json"), runner=object())
    ws, _ = await pair(await aiohttp_client(app), env)

    async def ask(msg, kind):
        await ws.send_json(msg)
        while (r := await ws.receive_json(timeout=10))["t"] != kind:
            pass
        return r

    assert await ask({"t": "deck_state"}, "deck_state") == {"t": "deck_state"}  # nothing to read, nothing claimed
    out = io.BytesIO()
    Image.effect_noise((96, 96), 90).convert("RGBA").save(out, "PNG")
    put = await ask({"t": "icon_put", "data": base64.b64encode(out.getvalue()).decode()}, "icon")
    assert put["img"] and put["art"].startswith("data:image/png;base64,")
    assert (await ask({"t": "icon_put", "data": "nope"}, "icon"))["img"] is None
