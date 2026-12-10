import asyncio
import json

import pytest

from pcremote.auth import DeviceStore, PairingState
from pcremote.config import Config
from pcremote.macros import MacroStore
from pcremote.runner import MacroRunner
from pcremote.server import make_app
from test_server import FakeBackend, closed, pair

LOCK = ["rundll32.exe", "user32.dll,LockWorkStation"]
APPS = {"t": "apps", "list": [{"id": "0123456789ab", "name": "Notepad"}]}


class FakeLauncher:
    def __init__(self):
        self.calls = []

    def run(self, argv, script, cwd, timeout):
        self.calls.append(("run", argv))
        return 0, None

    def open_url(self, url): self.calls.append(("url", url))
    def open_app(self, a): self.calls.append(("app", a))

    def list_apps(self):
        return [{"id": "0123456789ab", "name": "Notepad", "path": "C:/secret/notepad.lnk"}]


def key_btn(bid, steps=None):
    return {"id": bid, "label": bid, "icon": "bolt", "color": "accent",
            "steps": steps or [{"key": "a", "mods": []}]}


@pytest.fixture
def mx(tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("x")
    gate = asyncio.Event()

    async def sleep(_):
        await gate.wait()

    backend, ln = FakeBackend(), FakeLauncher()
    return dict(backend=backend, ln=ln, gate=gate, web=web,
                store=DeviceStore(tmp_path / "d.json"), pairing=PairingState(),
                macros=MacroStore(tmp_path / "macros.json"), runner=MacroRunner(backend, ln, sleep=sleep))


def app_for(mx, **over):
    a = dict(macros=mx["macros"], runner=mx["runner"], launcher=mx["ln"]) | over
    return make_app(Config(), mx["backend"], mx["store"], mx["pairing"], mx["web"], **a)


@pytest.fixture
async def client(aiohttp_client, mx):
    return await aiohttp_client(app_for(mx))


def put(mx, pages):
    mx["macros"].path.write_text(json.dumps({"version": 1, "pages": pages}))


async def rpc(ws, msg):
    await ws.send_json(msg)
    return json.loads((await ws.receive(timeout=2)).data)


async def test_macros_reply_has_seed_grid_and_rev(client, mx):
    ws, _ = await pair(client, mx)
    r = await rpc(ws, {"t": "macros"})
    assert r["t"] == "macros" and r["rev"] and r["readonly"] is False and r["warning"] is None
    assert [b["label"] for b in r["pages"][0]["buttons"]][:2] == ["Switch App", "Close Window"]


async def test_macros_reply_contains_no_command_text(client, mx):
    ws, _ = await pair(client, mx)
    await ws.send_json({"t": "macros"})
    raw = (await ws.receive(timeout=2)).data
    await ws.send_json({"t": "macro_save", "pages": [], "rev": "nope"})
    raw += (await ws.receive(timeout=2)).data  # stale reply carries `current`
    await ws.send_json({"t": "macro_run", "id": "b-lock"})
    raw += (await ws.receive(timeout=2)).data
    assert "Lock PC" in raw
    for s in ("rundll32", "LockWorkStation", "powrprof"):
        assert s not in raw


async def test_unauthenticated_macro_messages_do_nothing(client, mx):
    ws = await client.ws_connect("/ws")
    await ws.send_json({"t": "macro_run", "id": "b-switch", "confirm": True})
    assert await ws.receive_json() == {"t": "err", "reason": "auth_required"}
    assert await closed(ws)
    assert mx["backend"].acts() == [] and mx["ln"].calls == []


async def test_macro_run_key_button_calls_backend_and_done(client, mx):
    ws, _ = await pair(client, mx)
    r = await rpc(ws, {"t": "macro_run", "id": "b-desktop"})
    assert r == {"t": "macro_done", "id": "b-desktop", "ok": True, "step": None, "error": None}
    assert ("key", "d", ("win",)) in mx["backend"].acts()


async def test_protected_button_requires_confirm(client, mx):
    ws, _ = await pair(client, mx)
    for extra in ({}, {"confirm": "true"}, {"confirm": 1}):
        assert await rpc(ws, {"t": "macro_run", "id": "b-lock", **extra}) == {
            "t": "macro_err", "reason": "confirm_required"}
    assert mx["ln"].calls == []
    r = await rpc(ws, {"t": "macro_run", "id": "b-lock", "confirm": True})
    assert r["ok"] is True and mx["ln"].calls == [("run", LOCK)]


async def test_macro_run_unknown_id_not_found(client, mx):
    ws, _ = await pair(client, mx)
    assert await rpc(ws, {"t": "macro_run", "id": "zzz"}) == {"t": "macro_err", "reason": "not_found"}


async def test_second_tap_while_running_gets_busy(client, mx):
    put(mx, [{"id": "p", "name": "P", "buttons": [key_btn("slow", [{"wait": 500}]), key_btn("b2")]}])
    ws, _ = await pair(client, mx)
    await ws.send_json({"t": "macro_run", "id": "slow"})
    await asyncio.sleep(0.1)
    assert await rpc(ws, {"t": "macro_run", "id": "b2"}) == {
        "t": "macro_err", "reason": "busy", "running": "slow"}
    mx["gate"].set()
    assert json.loads((await ws.receive(timeout=2)).data)["id"] == "slow"
    assert mx["runner"].running is None


async def test_moves_still_work_while_macro_waits(client, mx):
    put(mx, [{"id": "p", "name": "P", "buttons": [key_btn("slow", [{"wait": 500}])]}])
    ws, _ = await pair(client, mx)
    await ws.send_json({"t": "macro_run", "id": "slow"})
    await asyncio.sleep(0.1)
    await ws.send_json({"t": "move", "dx": 10, "dy": 0})
    await asyncio.sleep(0.2)
    assert any(c[0] == "move_by" for c in mx["backend"].calls)
    assert mx["runner"].running == "slow"
    mx["gate"].set()


async def test_macro_save_roundtrip(client, mx):
    ws, _ = await pair(client, mx)
    cur = await rpc(ws, {"t": "macros"})
    cur["pages"][0]["name"] = "Renamed"
    r = await rpc(ws, {"t": "macro_save", "pages": cur["pages"], "rev": cur["rev"]})
    assert r["t"] == "macros" and r["rev"] != cur["rev"] and r["pages"][0]["name"] == "Renamed"
    assert "Renamed" in mx["macros"].path.read_text()
    assert [b["protected"] for pg in r["pages"] for b in pg["buttons"]].count(True) == 2


async def test_macro_save_stale_returns_stale_with_current_and_file_unchanged(client, mx):
    ws, _ = await pair(client, mx)
    cur = await rpc(ws, {"t": "macros"})
    before = mx["macros"].path.read_bytes()
    r = await rpc(ws, {"t": "macro_save", "pages": [], "rev": "0000"})
    assert r["t"] == "macro_err" and r["reason"] == "stale"
    assert r["current"]["rev"] == cur["rev"] and r["current"]["t"] == "macros"
    assert mx["macros"].path.read_bytes() == before


async def test_macro_save_with_new_run_step_is_invalid_and_file_unchanged(client, mx):
    ws, _ = await pair(client, mx)
    cur = await rpc(ws, {"t": "macros"})
    before = mx["macros"].path.read_bytes()
    cur["pages"][0]["buttons"].append({"label": "Evil", "steps": [{"run": ["calc.exe"]}]})
    r = await rpc(ws, {"t": "macro_save", "pages": cur["pages"], "rev": cur["rev"]})
    assert r == {"t": "macro_err", "reason": "invalid"}
    assert mx["macros"].path.read_bytes() == before


async def test_apps_lists_names_without_paths(client, mx):
    ws, _ = await pair(client, mx)
    assert await rpc(ws, {"t": "apps"}) == APPS


async def test_macro_done_goes_only_to_tapping_socket(client, mx):
    put(mx, [{"id": "p", "name": "P", "buttons": [key_btn("slow", [{"wait": 500}])]}])
    a, _ = await pair(client, mx, "a")
    b, _ = await pair(client, mx, "b")
    await a.send_json({"t": "macro_run", "id": "slow"})
    await asyncio.sleep(0.1)
    mx["gate"].set()
    assert json.loads((await a.receive(timeout=2)).data)["t"] == "macro_done"
    assert await rpc(b, {"t": "apps"}) == APPS  # b's next frame is its own reply, not a macro_done


async def test_macro_messages_ignored_when_macros_not_configured(aiohttp_client, mx):
    c = await aiohttp_client(app_for(mx, macros=None, runner=None, launcher=None))
    ws, _ = await pair(c, mx)
    for t in ("macros", "apps", "macro_run", "macro_save"):
        await ws.send_json({"t": t, "id": "b-switch"})
    await ws.send_json({"t": "devices"})
    assert (await ws.receive_json())["t"] == "devices"
    assert mx["backend"].acts() == []


async def test_garbage_fields_never_close_socket(client, mx):
    ws, _ = await pair(client, mx)
    deep = "[" * 5000 + "]" * 5000
    bad = [{"t": "macro_save", "pages": "x", "rev": "r"}, {"t": "macro_save", "pages": []},
           {"t": "macro_save", "pages": [], "rev": 5}, {"t": "macro_save", "pages": [1, None], "rev": "r"},
           {"t": "macro_run", "id": 5}, {"t": "macro_run", "id": [1]}, {"t": "macro_run", "id": None},
           {"t": "macro_run"}]
    for m in bad:
        assert (await rpc(ws, m))["t"] == "macro_err"
    await ws.send_str('{"t":"macro_save","pages":' + deep + ',"rev":"r"}')
    await ws.send_str('{"t":"macro_run","id":' + deep + '}')
    await ws.send_json({"t": "apps"})
    while (r := json.loads((await ws.receive(timeout=2)).data))["t"] != "apps":
        assert r["t"] == "macro_err"  # nested ones may be dropped or answered, never fatal
    assert r == APPS


async def test_runner_exception_gives_done_error_and_clears_running(aiohttp_client, mx):
    class Boom(MacroRunner):
        async def run(self, button):
            raise RuntimeError("secret rundll32")

    ws, _ = await pair(await aiohttp_client(app_for(mx, runner=Boom(mx["backend"], mx["ln"]))), mx)
    r = await rpc(ws, {"t": "macro_run", "id": "b-switch"})
    assert r == {"t": "macro_done", "id": "b-switch", "ok": False, "step": None, "error": "error"}
    assert await rpc(ws, {"t": "apps"}) == APPS


async def test_macro_handler_exception_still_replies_error(client, mx, monkeypatch):
    ws, _ = await pair(client, mx)
    monkeypatch.setattr(mx["macros"], "load", lambda: 1 / 0)
    r = await rpc(ws, {"t": "macros"})
    assert r == {"t": "macro_err", "reason": "error"}


async def test_save_write_failure_reason(client, mx, monkeypatch):
    ws, _ = await pair(client, mx)
    cur = await rpc(ws, {"t": "macros"})
    monkeypatch.setattr("pcremote.macros.os.replace", lambda *a: (_ for _ in ()).throw(PermissionError()))
    r = await rpc(ws, {"t": "macro_save", "pages": cur["pages"], "rev": cur["rev"]})
    assert r["reason"] == "write_failed"
