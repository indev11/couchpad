import json

import pytest

from pcremote import launcher as L
from pcremote.auth import DeviceStore, PairingState
from pcremote.config import Config
from pcremote.launcher import Launcher, spotify_uri
from pcremote.nowplaying import NowPlaying, shape
from pcremote.server import make_app
from test_server import FakeBackend, pair


def test_shape_caps_strings_and_clamps_position():
    r = shape({"title": "t" * 500, "artist": "a", "app": "Spotify.exe", "playing": True, "pos": 999, "dur": 100})
    assert len(r["title"]) == 200 and r["pos"] == 100 and r["dur"] == 100 and r["playing"] is True


def test_shape_unknown_duration_drops_position_and_no_session_is_none():
    assert shape({"title": "x", "pos": 5, "dur": 0})["pos"] is None
    assert shape({"title": "x", "pos": -1, "dur": 10})["pos"] is None
    assert shape(None) is None and shape({"title": "", "artist": ""}) is None


def test_get_uses_fake_and_swallows_errors():
    assert NowPlaying(lambda: {"title": "Song", "artist": "Me", "playing": False}).get()["title"] == "Song"

    def boom():
        raise OSError("no winrt")
    assert NowPlaying(boom).get() is None


def test_spotify_uri_encoding_and_rejections():
    assert spotify_uri() == "spotify:"
    assert spotify_uri("daft punk & co/x") == "spotify:search:daft%20punk%20%26%20co%2Fx"
    for bad in ("", "  ", "a\nb", "a\x00b", "a\x7fb", "x" * 101, 5, ["a"]):
        with pytest.raises(ValueError):
            spotify_uri(bad)
    assert len(spotify_uri("x" * 100)) == len("spotify:search:") + 100


def test_launcher_open_spotify_starts_uri(monkeypatch):
    calls = []
    monkeypatch.setattr(L.os, "startfile", lambda p: calls.append(p), raising=False)
    Launcher([]).open_spotify("hi there")
    assert calls == ["spotify:search:hi%20there"]
    with pytest.raises(ValueError):
        Launcher([]).open_spotify("a\tb")
    assert calls == ["spotify:search:hi%20there"]


class FakeLauncher:
    def __init__(self): self.calls = []
    def open_spotify(self, q=None):
        self.calls.append(q)
        spotify_uri(q)


@pytest.fixture
async def rig(aiohttp_client, tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("x")
    reads, ln = [], FakeLauncher()
    state = {"raw": {"title": "Song", "artist": "Me", "app": "Spotify.exe", "playing": True, "pos": 5, "dur": 200}}

    def reader():
        reads.append(1)
        return state["raw"]

    env = dict(store=DeviceStore(tmp_path / "d.json"), pairing=PairingState())
    app = make_app(Config(), FakeBackend(), env["store"], env["pairing"], web, launcher=ln, nowplaying=NowPlaying(reader))
    client = await aiohttp_client(app)
    return client, env, ln, reads, state


async def test_unauthenticated_nowplaying_and_spotify_get_nothing(rig):
    client, _, ln, reads, _ = rig
    ws = await client.ws_connect("/ws")
    await ws.send_json({"t": "nowplaying"})
    assert json.loads((await ws.receive(timeout=2)).data)["reason"] == "auth_required"
    ws = await client.ws_connect("/ws")
    await ws.send_json({"t": "spotify", "act": "open"})
    await ws.receive(timeout=2)
    assert reads == [] and ln.calls == []


async def test_nowplaying_reply_and_none(rig):
    client, env, _, _, state = rig
    ws, _ = await pair(client, env)
    await ws.send_json({"t": "nowplaying"})
    r = json.loads((await ws.receive(timeout=2)).data)
    assert r == {"t": "nowplaying", "title": "Song", "artist": "Me", "app": "Spotify.exe", "playing": True, "pos": 5.0, "dur": 200.0}
    state["raw"] = None
    await ws.send_json({"t": "nowplaying"})
    assert json.loads((await ws.receive(timeout=2)).data) == {"t": "nowplaying", "none": True}


async def test_spotify_open_search_and_rejections(rig):
    client, env, ln, _, _ = rig
    ws, _ = await pair(client, env)

    async def ask(msg):
        await ws.send_json(msg)
        return json.loads((await ws.receive(timeout=2)).data)

    assert await ask({"t": "spotify", "act": "open"}) == {"t": "spotify_done", "ok": True}
    assert await ask({"t": "spotify", "act": "search", "q": "abba"}) == {"t": "spotify_done", "ok": True}
    assert ln.calls == [None, "abba"]
    for bad in ({"act": "search", "q": "a\nb"}, {"act": "search", "q": "x" * 101}, {"act": "search"}, {"act": "rm"}, {}):
        assert await ask({"t": "spotify", **bad}) == {"t": "spotify_done", "ok": False}
