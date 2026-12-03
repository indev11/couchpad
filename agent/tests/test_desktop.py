import json
import re

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

from pcremote import desktop
from pcremote.auth import DeviceStore, PairingState
from pcremote.config import Config
from pcremote.macros import MacroStore
from pcremote.runner import MacroRunner
from pcremote.server import make_app
from test_server import FakeBackend, pair
from test_server_macros import FakeLauncher

RUN = ["notepad.exe", "C:\\SECRETDIR\\notes.txt"]
ROUTES = [("GET", "/desktop"), ("GET", "/desktop/app.js"), ("GET", "/desktop/desktop.css"), ("GET", "/firstrun"),
          ("GET", "/devices"), ("GET", "/desktop/api/connect"), ("POST", "/desktop/api/pin"),
          ("GET", "/desktop/api/devices"), ("POST", "/desktop/api/revoke"), ("GET", "/desktop/api/macros"),
          ("POST", "/desktop/api/macros"), ("GET", "/desktop/api/apps"), ("POST", "/desktop/api/open"),
          ("GET", "/desktop/api/settings"), ("POST", "/desktop/api/settings")]
API_POSTS = [p for m, p in ROUTES if m == "POST"]


class FakeAutostart:
    def __init__(self):
        self.on, self.calls = False, []

    def is_enabled(self): return self.on
    def enable(self): self.calls.append("on"); self.on = True
    def disable(self): self.calls.append("off"); self.on = False


@pytest.fixture
def dx(tmp_path):
    web_dir = tmp_path / "web"
    web_dir.mkdir()
    (web_dir / "index.html").write_text("<title>Couchpad</title>")
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.json").write_text('{"port": 8765, "allow_public": false}')
    opened, auto, backend = [], FakeAutostart(), FakeBackend()
    backend.fullscreen_key = "f"
    macros, ln = MacroStore(home / "macros.json"), FakeLauncher()
    d = dict(store=DeviceStore(home / "d.json"), pairing=PairingState(), macros=macros, opened=opened, auto=auto,
             home=home, backend=backend, cfg=Config())
    d["app"] = make_app(d["cfg"], backend, d["store"], d["pairing"], web_dir, macros, MacroRunner(backend, ln), ln,
                        desktop_opts=dict(addresses=lambda: ["192.168.1.5", "10.0.0.4"], autostart=auto,
                                          open_path=opened.append, data_dir=home))
    return d


@pytest.fixture
async def c(aiohttp_client, dx):
    client = await aiohttp_client(dx["app"])
    html = await (await client.get("/desktop")).text()
    client.token = re.search(r'name="csrf" content="([^"]+)"', html)[1]
    client.origin = f"http://{client.host}:{client.port}"
    return client


def hdr(c, **over):
    h = {"Origin": c.origin, desktop.CSRF_HEADER: c.token, "Content-Type": "application/json"}
    h.update(over)
    return {k: v for k, v in h.items() if v is not None}


async def post(c, path, body, **over):
    return await c.post(path, data=json.dumps(body), headers=hdr(c, **over))


async def get(c, path):
    return await c.get(path, headers={desktop.CSRF_HEADER: c.token})


class _T:
    def __init__(self, ip): self.ip = ip
    def get_extra_info(self, name, default=None): return (self.ip, 5555) if name == "peername" else default


async def _hit(app, method, path, ip, headers):
    """Run a request through the app's real middleware chain with a spoofed peer."""
    req = make_mocked_request(method, path, app=app, headers=headers, transport=_T(ip))
    match = await app.router.resolve(req)
    req._match_info = match
    handler = match.handler
    for mw in reversed(app.middlewares):
        handler = (lambda m, h: lambda r: m(r, h))(mw, handler)
    try:
        return (await handler(req)).status
    except web.HTTPException as e:
        return e.status


# ---- page ----

async def test_page_has_csp_frame_deny_token_and_no_inline_script(c):
    r = await c.get("/desktop")
    html = await r.text()
    assert r.status == 200
    assert "default-src 'self'" in r.headers["Content-Security-Policy"] and r.headers["X-Frame-Options"] == "DENY"
    assert "Access-Control-Allow-Origin" not in r.headers
    assert len(c.token) >= 32 and "__CSRF__" not in html
    assert not re.search(r"<script(?![^>]*\bsrc=)", html) and " style=" not in html
    assert not re.search(r"\son[a-z]+=", html)  # no inline handlers either
    js = await c.get("/desktop/app.js")
    assert js.status == 200 and js.content_type == "text/javascript" and js.headers["X-Frame-Options"] == "DENY"


async def test_static_only_serves_desktop_files(c):
    for p in ("/desktop/..%2fagent%2fpcremote%2fdesktop.py", "/desktop/nope.js", "/desktop/model.test.mjs"):
        assert (await c.get(p)).status == 404


# ---- refusals (each must fail if its guard is removed) ----

@pytest.mark.parametrize("method,path", ROUTES)
async def test_lan_peer_gets_403_everywhere(dx, method, path):
    assert await _hit(dx["app"], method, path, "192.168.1.5", {"Host": "192.168.1.9:8765"}) == 403
    assert await _hit(dx["app"], method, path, "192.168.1.5", {"Host": "127.0.0.1:8765"}) == 403  # spoofed Host


@pytest.mark.parametrize("method,path", ROUTES)
async def test_rebinding_host_is_refused(dx, method, path):
    assert await _hit(dx["app"], method, path, "127.0.0.1", {"Host": "evil.example:8765"}) == 403


async def test_page_works_for_loopback_hosts(dx):
    for host in ("127.0.0.1:8765", "localhost:8765", "[::1]:8765"):
        assert await _hit(dx["app"], "GET", "/desktop", "127.0.0.1", {"Host": host}) == 200


@pytest.mark.parametrize("path", API_POSTS)
async def test_post_without_or_with_foreign_origin_is_refused(c, dx, path):
    pin = dx["pairing"].pin
    for origin in (None, "http://evil.example", "null", f"https://{c.host}:{c.port}"):
        assert (await post(c, path, {}, Origin=origin)).status == 403
    assert dx["pairing"].pin == pin


@pytest.mark.parametrize("path", API_POSTS)
async def test_post_without_or_with_wrong_csrf_is_refused(c, dx, path):
    pin = dx["pairing"].pin
    for tok in (None, "", "x" * 43, c.token[:-1]):
        assert (await post(c, path, {}, **{desktop.CSRF_HEADER: tok})).status == 403
    assert dx["pairing"].pin == pin


@pytest.mark.parametrize("path", [p for m, p in ROUTES if m == "GET" and "/api/" in p])
async def test_api_get_needs_csrf_too(c, path):
    assert (await c.get(path)).status == 403
    assert (await get(c, path)).status == 200


@pytest.mark.parametrize("ctype", [None, "text/plain", "application/x-www-form-urlencoded", "multipart/form-data"])
async def test_non_json_content_type_is_refused(c, dx, ctype):
    pin = dx["pairing"].pin
    r = await c.post("/desktop/api/pin", data="{}", headers=hdr(c, **{"Content-Type": ctype}))
    assert r.status == 415
    assert dx["pairing"].pin == pin


async def test_oversized_body_is_refused(c, dx):
    before = dx["macros"].load().rev
    big = {"pages": [], "rev": before, "pad": "x" * (desktop.MAX_BODY + 1)}
    assert (await post(c, "/desktop/api/macros", big)).status == 413

    async def chunked():  # no Content-Length: the streaming cap must catch it
        yield b'{"pages": [], "pad": "'
        for _ in range(desktop.MAX_BODY // 65536 + 2):
            yield b"x" * 65536
        yield b'"}'
    r = await c.post("/desktop/api/macros", data=chunked(), headers=hdr(c))
    assert r.status == 413
    assert dx["macros"].load().rev == before


async def test_no_cors_headers_even_on_preflight(c):
    r = await c.options("/desktop/api/macros", headers={"Origin": "http://evil.example",
                                                         "Access-Control-Request-Method": "POST"})
    assert r.status in (403, 405) and not any(h.lower().startswith("access-control") for h in r.headers)
    r = await get(c, "/desktop/api/macros")
    assert not any(h.lower().startswith("access-control") for h in r.headers)


# ---- connect / phones ----

async def test_connect_info_and_new_pin(c, dx):
    j = await (await get(c, "/desktop/api/connect")).json()
    assert j["pin"] == dx["pairing"].pin and j["addresses"] == ["192.168.1.5", "10.0.0.4"]
    assert j["url"] == "http://192.168.1.5:8765" and "<svg" in j["qr"] and "netsh advfirewall" in j["firewall"]
    old = j["pin"]
    j2 = await (await post(c, "/desktop/api/pin", {})).json()
    assert j2["pin"] == dx["pairing"].pin and (j2["pin"] != old or j2["qr"])


async def test_old_pages_redirect_into_the_window(c):
    for path, frag in (("/firstrun", "#connect"), ("/devices", "#phones")):
        r = await c.get(path, allow_redirects=False)
        assert r.status == 302 and r.headers["Location"] == "/desktop" + frag


async def test_revoke_and_live_count(c, dx):
    ws, _ = await pair(c, dx)
    j = await (await get(c, "/desktop/api/devices")).json()
    assert j["connected"] == 1 and j["devices"][0]["name"] == "phone" and j["devices"][0]["connected"]
    dev = j["devices"][0]["id"]
    assert (await post(c, "/desktop/api/revoke", {"id": "nope"})).status == 404
    j = await (await post(c, "/desktop/api/revoke", {"id": dev})).json()
    assert j["devices"] == [] and dx["store"].list() == []
    await ws.close()


# ---- macros ----

async def test_desktop_saves_run_step_and_phone_never_sees_it(c, dx):
    cur = await (await get(c, "/desktop/api/macros")).json()
    assert any("run" in s for p in cur["pages"] for b in p["buttons"] for s in b["steps"])  # full view on the PC
    cur["pages"][0]["buttons"].append({"label": "Notes", "icon": "text", "color": "green",
                                       "steps": [{"run": RUN, "timeout": 10}]})
    r = await post(c, "/desktop/api/macros", {"pages": cur["pages"], "rev": cur["rev"]})
    j = await r.json()
    assert r.status == 200 and j["rev"] != cur["rev"]
    assert {"run": RUN, "timeout": 10} in [s for b in j["pages"][0]["buttons"] for s in b["steps"]]
    assert "SECRETDIR" in dx["macros"].path.read_text()
    ws, _ = await pair(c, dx)
    await ws.send_json({"t": "macros"})
    raw = (await ws.receive(timeout=2)).data
    assert "Notes" in raw and "SECRETDIR" not in raw and "notepad" not in raw
    await ws.close()


async def test_desktop_save_stale_rev_is_409_with_current_and_file_unchanged(c, dx):
    cur = await (await get(c, "/desktop/api/macros")).json()
    before = dx["macros"].path.read_bytes()
    r = await post(c, "/desktop/api/macros", {"pages": cur["pages"], "rev": "0000"})
    j = await r.json()
    assert r.status == 409 and j["error"] == "stale" and j["current"]["rev"] == cur["rev"]
    assert dx["macros"].path.read_bytes() == before


@pytest.mark.parametrize("bad", [
    [{"name": "P", "buttons": [{"label": "X", "steps": [{"run": "notalist"}]}]}],
    [{"name": "P", "buttons": [{"label": "X", "steps": [{"run": ["a"], "shell": True}]}]}],
    [{"name": "", "buttons": []}],
    [{"name": "P", "buttons": [{"label": "X", "steps": []}]}],
    "notalist",
])
async def test_desktop_save_invalid_is_422_and_file_unchanged(c, dx, bad):
    cur = await (await get(c, "/desktop/api/macros")).json()
    before = dx["macros"].path.read_bytes()
    r = await post(c, "/desktop/api/macros", {"pages": bad, "rev": cur["rev"]})
    assert r.status == 422 and (await r.json())["error"] == "invalid"
    assert dx["macros"].path.read_bytes() == before


async def test_readonly_file_shows_warning_and_refuses_save(c, dx):
    dx["macros"].path.write_text(json.dumps({"version": 1, "pages": [{"id": "p", "name": "P", "buttons": [
        {"id": "x", "label": "Bad", "steps": [{"run": 5}]}]}]}))
    cur = await (await get(c, "/desktop/api/macros")).json()
    assert cur["readonly"] and "errors" in cur["warning"] and cur["path"].endswith("macros.json")
    before = dx["macros"].path.read_bytes()
    r = await post(c, "/desktop/api/macros", {"pages": cur["pages"], "rev": cur["rev"]})
    assert r.status == 423 and dx["macros"].path.read_bytes() == before


async def test_open_macros_and_data_folder(c, dx):
    assert (await post(c, "/desktop/api/open", {"target": "macros"})).status == 200
    assert (await post(c, "/desktop/api/open", {"target": "data"})).status == 200
    assert (await post(c, "/desktop/api/open", {"target": "C:\\Windows"})).status == 422
    assert dx["opened"] == [dx["macros"].path, dx["home"]]


async def test_apps_names_only(c):
    assert await (await get(c, "/desktop/api/apps")).json() == {"apps": [{"id": "0123456789ab", "name": "Notepad"}]}


# ---- settings ----

async def test_settings_read(c, dx):
    j = await (await get(c, "/desktop/api/settings")).json()
    assert j["autostart"] is False and j["fullscreen_key"] == "f" and j["allow_public"] is False
    assert j["version"] and j["data_dir"] == str(dx["home"]) and "f11" in j["keys"]


async def test_settings_write_persists_and_applies_live(c, dx):
    r = await post(c, "/desktop/api/settings", {"fullscreen_key": "f11", "gain": 2, "accel": 0.1})
    assert r.status == 200
    saved = json.loads((dx["home"] / "config.json").read_text())
    assert saved == {"port": 8765, "allow_public": False, "fullscreen_key": "f11", "gain": 2.0, "accel": 0.1}
    assert dx["cfg"].gain == 2.0 and dx["cfg"].fullscreen_key == "f11" and dx["backend"].fullscreen_key == "f11"


@pytest.mark.parametrize("bad", [{}, {"allow_public": True}, {"port": 1}, {"gain": 99}, {"gain": True},
                                 {"accel": -1}, {"fullscreen_key": "F11"}, {"fullscreen_key": "nope"},
                                 {"autostart": "yes"}, {"gain": 2, "allow_public": True}])
async def test_settings_rejects_bad_values_and_allow_public(c, dx, bad):
    before = (dx["home"] / "config.json").read_bytes()
    assert (await post(c, "/desktop/api/settings", bad)).status == 422
    assert (dx["home"] / "config.json").read_bytes() == before and dx["cfg"].allow_public is False


async def test_settings_refuses_to_overwrite_unreadable_config(c, dx):
    (dx["home"] / "config.json").write_text("{oops")
    assert (await post(c, "/desktop/api/settings", {"gain": 2})).status == 409
    assert (dx["home"] / "config.json").read_text() == "{oops"


async def test_autostart_toggle_uses_injected_module(c, dx):
    j = await (await post(c, "/desktop/api/settings", {"autostart": True})).json()
    assert j["autostart"] is True
    j = await (await post(c, "/desktop/api/settings", {"autostart": False})).json()
    assert j["autostart"] is False and dx["auto"].calls == ["on", "off"]
