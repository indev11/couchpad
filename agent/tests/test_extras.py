"""Send to PC, window list, volume mixer and OBS, all with fakes: no real clipboard, volume or windows."""
import sys

import pytest
from aiohttp import web

from pcremote.auth import DeviceStore, PairingState
from pcremote.config import Config
from pcremote.obs import Obs, ObsError, auth_string
from pcremote.server import make_app
from test_server import FakeBackend, pair
from test_server_macros import FakeLauncher


class FakeDesk:
    def __init__(self):
        self.clip, self.calls = None, []
        self.rows = [{"id": 11, "app": "Chrome", "title": "Video", "front": True, "admin": False},
                     {"id": 22, "app": "Taskmgr", "title": "Task Manager", "front": False, "admin": True}]

    def windows(self): return [dict(r) for r in self.rows]
    def focus(self, wid): self.calls.append(("focus", wid)); return True
    def close(self, wid): self.calls.append(("close", wid)); return True
    def set_clipboard(self, text): self.clip = text; return True


class FakeMixer:
    def __init__(self): self.calls = []
    def rows(self): return [{"id": "master", "name": "Everything", "volume": 50, "muted": False}]
    def set(self, *a): self.calls.append(a)


async def start(aiohttp_client, tmp_path, cfg=None, **extras):
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "index.html").write_text("x")
    env = dict(store=DeviceStore(tmp_path / "d.json"), pairing=PairingState())
    app = make_app(cfg or Config(), FakeBackend(), env["store"], env["pairing"], tmp_path / "web", **extras)
    client = await aiohttp_client(app)
    ws, _ = await pair(client, env)
    return ws


async def ask(ws, **msg):
    await ws.send_json(msg)
    return await ws.receive_json(timeout=2)


async def test_send_to_pc_copies_text_and_opens_only_web_links(aiohttp_client, tmp_path):
    desk, launcher = FakeDesk(), FakeLauncher()
    opened = []

    def open_url(url):
        from pcremote.launcher import url_ok
        if not url_ok(url):
            raise ValueError("invalid url")
        opened.append(url)

    launcher.open_url = open_url
    ws = await start(aiohttp_client, tmp_path, desk=desk, launcher=launcher)
    assert (await ask(ws, t="clip", s="hello\nthere"))["ok"] is True and desk.clip == "hello\nthere"
    assert (await ask(ws, t="clip", s="x" * 10001))["ok"] is False
    assert (await ask(ws, t="open_url", url="https://example.com/a"))["ok"] is True
    for bad in ("file:///C:/Windows/System32/cmd.exe", "calc.exe", "ms-settings:", None):
        assert (await ask(ws, t="open_url", url=bad))["ok"] is False
    assert opened == ["https://example.com/a"]


async def test_only_listed_ordinary_windows_can_be_switched_or_closed(aiohttp_client, tmp_path):
    desk = FakeDesk()
    ws = await start(aiohttp_client, tmp_path, desk=desk)
    assert [w["id"] for w in (await ask(ws, t="windows"))["list"]] == [11, 22]
    assert (await ask(ws, t="window", act="focus", id=11))["ok"] is True
    for msg in (dict(act="focus", id=99), dict(act="close", id=22), dict(act="windows", id=11)):
        assert (await ask(ws, t="window", **msg))["ok"] is False
    assert desk.calls == [("focus", 11)]


async def test_mixer_sets_clamped_volume_and_replies_after_mute(aiohttp_client, tmp_path):
    mixer = FakeMixer()
    ws = await start(aiohttp_client, tmp_path, mixer=mixer)
    await ws.send_json({"t": "mix_set", "id": "master", "volume": 400})  # no reply while dragging
    assert (await ask(ws, t="mix_set", id="master", muted=True))["rows"][0]["name"] == "Everything"
    assert mixer.calls == [("master", 100, None), ("master", None, True)]


async def test_obs_is_off_until_turned_on(aiohttp_client, tmp_path):
    ws = await start(aiohttp_client, tmp_path, obs=object())
    await ws.send_json({"t": "obs"})  # ignored
    assert (await ask(ws, t="ping"))["t"] == "pong"


async def fake_obs(aiohttp_server, password, log):
    async def handler(request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_json({"op": 0, "d": {"rpcVersion": 1, "authentication": {"salt": "s", "challenge": "c"}}})
        if (await ws.receive_json())["d"].get("authentication") != auth_string(password, "s", "c"):
            await ws.close(code=4009)
            return ws
        await ws.send_json({"op": 2, "d": {}})
        data = {"GetSceneList": {"currentProgramSceneName": "Game", "scenes": [{"sceneName": "Break"}, {"sceneName": "Game"}]},
                "GetRecordStatus": {"outputActive": True, "outputTimecode": "00:04:12.500"},
                "GetStreamStatus": {"outputActive": False, "outputTimecode": "00:00:00.000"}}
        async for msg in ws:
            d = msg.json()["d"]
            log.append((d["requestType"], d["requestData"]))
            await ws.send_json({"op": 7, "d": {"requestStatus": {"result": True}, "responseData": data.get(d["requestType"])}})
        return ws

    app = web.Application()
    app.router.add_get("/", handler)
    return await aiohttp_server(app)


async def test_obs_status_and_actions(aiohttp_server):
    log = []
    srv = await fake_obs(aiohttp_server, "pw", log)
    obs = Obs(Config(obs=True, obs_port=srv.port, obs_password="pw"))
    assert await obs.status() == {"scene": "Game", "scenes": ["Game", "Break"], "record": "00:04:12", "stream": None}
    await obs.act("scene", "Break")
    assert log[-1] == ("SetCurrentProgramScene", {"sceneName": "Break"})
    with pytest.raises(ObsError):
        await obs.act("RemoveScene")
    with pytest.raises(ObsError, match="password"):
        await Obs(Config(obs=True, obs_port=srv.port, obs_password="wrong")).status()


async def test_the_phone_can_take_the_front_back_from_an_administrator_window(aiohttp_client, tmp_path):
    desk, front = FakeDesk(), {"admin": True}
    desk.leave_admin = lambda: front.update(admin=False) or True
    ws = await start(aiohttp_client, tmp_path, desk=desk, admin_in_front=lambda: front["admin"], is_locked=lambda: False)
    assert await ask(ws, t="ping") == {"t": "pong", "admin": True}
    assert await ask(ws, t="leave_admin") == {"t": "pong"}


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_leaving_an_administrator_window_takes_the_frontmost_ordinary_one(monkeypatch):
    from pcremote import winctl
    desk, focused = winctl.Desk(), []
    monkeypatch.setattr(desk, "focus", lambda wid: focused.append(wid) or True)
    monkeypatch.setattr(desk, "windows", lambda: [{"id": 1, "admin": True}, {"id": 2, "admin": False}, {"id": 3, "admin": False}])
    assert desk.leave_admin() and focused == [2]
