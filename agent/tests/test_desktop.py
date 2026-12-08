import json
import re

import pytest
from aiohttp import CookieJar, web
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
ROUTES = [("GET", "/desktop/login"), ("GET", "/desktop"), ("GET", "/desktop/app.js"), ("GET", "/desktop/desktop.css"), ("GET", "/firstrun"),
          ("GET", "/devices"), ("GET", "/desktop/api/connect"), ("POST", "/desktop/api/pin"), ("POST", "/desktop/api/alive"),
          ("GET", "/desktop/api/devices"), ("POST", "/desktop/api/revoke"), ("GET", "/desktop/api/macros"),
          ("POST", "/desktop/api/macros"), ("GET", "/desktop/api/apps"), ("POST", "/desktop/api/open"),
          ("GET", "/desktop/api/settings"), ("POST", "/desktop/api/settings")]
API_POSTS = [p for m, p in ROUTES if m == "POST"]


class FakeUpdater:
    def __init__(self):
        self.found, self.installed = None, []

    def check(self): return self.found
    def can_install(self): return True
    def download(self, release): return "setup.exe"
    def install(self, path, window=False): self.installed.append((path, window))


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
             home=home, backend=backend, cfg=Config(), updater=FakeUpdater())
    d["app"] = make_app(d["cfg"], backend, d["store"], d["pairing"], web_dir, macros, MacroRunner(backend, ln), ln,
                        desktop_opts=dict(addresses=lambda: ["192.168.1.5", "10.0.0.4"], autostart=auto,
                                          open_path=opened.append, data_dir=home,
                                          reach=lambda ip, port: d.get("reach"), updater=d["updater"]))
    return d


@pytest.fixture
async def c(aiohttp_client, dx):
    client = await aiohttp_client(dx["app"], cookie_jar=CookieJar(unsafe=True))
    r = await client.get("/desktop/login", params={"k": dx["app"][desktop.DESKTOP_KEY]})
    html = await r.text()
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
    login = "/desktop/login?k=" + dx["app"][desktop.DESKTOP_KEY]  # the right key does not help either
    assert await _hit(dx["app"], "GET", login, "127.0.0.1", {"Host": "evil.example:8765"}) == 403


async def test_page_works_for_loopback_hosts(dx):
    for host in ("127.0.0.1:8765", "localhost:8765", "[::1]:8765"):
        path = "/desktop/login?k=" + dx["app"][desktop.DESKTOP_KEY]
        assert await _hit(dx["app"], "GET", path, "127.0.0.1", {"Host": host}) == 302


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


# ---- launch key and cookie (I1) ----

async def test_without_cookie_page_and_api_are_refused(aiohttp_client, dx):
    raw = await aiohttp_client(dx["app"], cookie_jar=CookieJar(unsafe=True))
    for path in ("/desktop", "/desktop/app.js", "/firstrun", "/devices"):
        r = await raw.get(path, allow_redirects=False)
        assert r.status == 403 and "python -m pcremote desktop" in await r.text()
    page = await raw.get("/desktop/login", params={"k": dx["app"][desktop.DESKTOP_KEY]})
    tok = re.search(r'name="csrf" content="([^"]+)"', await page.text())[1]
    raw.session.cookie_jar.clear()
    r = await raw.get("/desktop/api/connect", headers={desktop.CSRF_HEADER: tok})
    assert r.status == 403  # the CSRF token alone is not enough
    r = await raw.post("/desktop/api/pin", data="{}", headers={desktop.CSRF_HEADER: tok, "Content-Type": "application/json",
                                                              "Origin": f"http://{raw.host}:{raw.port}"})
    assert r.status == 403


@pytest.mark.parametrize("k", ["", "nope", "x" * 43])
async def test_wrong_launch_key_sets_no_cookie(aiohttp_client, dx, k):
    raw = await aiohttp_client(dx["app"], cookie_jar=CookieJar(unsafe=True))
    r = await raw.get("/desktop/login", params={"k": k}, allow_redirects=False)
    assert r.status == 403 and desktop.COOKIE not in r.cookies


async def test_login_sets_strict_httponly_cookie_and_drops_key_from_url(aiohttp_client, dx):
    raw = await aiohttp_client(dx["app"], cookie_jar=CookieJar(unsafe=True))
    key = dx["app"][desktop.DESKTOP_KEY]
    assert desktop.read_key(dx["home"]) is None  # not written until the port is ours
    dx["app"][desktop.PUBLISH_KEY]()
    assert (dx["home"] / desktop.KEY_FILE).read_text() == key == desktop.read_key(dx["home"])
    for to, loc in (("phones", "/desktop#phones"), (None, "/desktop"), ("javascript:x", "/desktop"), ("//evil", "/desktop")):
        r = await raw.get("/desktop/login", params={"k": key, **({"to": to} if to else {})}, allow_redirects=False)
        assert r.status == 302 and r.headers["Location"] == loc and key not in r.headers["Location"]
        cookie = r.headers["Set-Cookie"]
        assert "HttpOnly" in cookie and "SameSite=Strict" in cookie and key not in cookie
    assert (await raw.get("/firstrun", allow_redirects=False)).status == 302


# ---- strict Host (M4) and pairing state (M2) ----

@pytest.mark.parametrize("host", ["127.0.0.1.evil.example", "localhost.", "127.0.0.1:80@evil.example", "127.0.0.1:x",
                                  "[::1]x", "127.0.0.1:8765 ", "", "evil.example#@127.0.0.1"])
async def test_odd_host_headers_are_refused(dx, host):
    login = "/desktop/login?k=" + dx["app"][desktop.DESKTOP_KEY]
    assert await _hit(dx["app"], "GET", login, "127.0.0.1", {"Host": host}) == 403


async def test_new_pin_lifts_disable_and_connect_shows_state(c, dx):
    p = dx["pairing"]
    p._lockout = 0  # let each 5-PIN lockout lapse at once so 30 wrong PINs disable pairing
    for _ in range(30):
        p.try_pin("x")
    j = await (await get(c, "/desktop/api/connect")).json()
    assert j["pairing"] == "disabled"
    j = await (await post(c, "/desktop/api/pin", {})).json()
    assert j["pairing"] == "ok" and p.try_pin(p.pin).name == "OK"


# ---- headers on the phone files (M3) ----

async def test_phone_files_get_csp_and_frame_deny(c):
    r = await c.get("/")
    assert "default-src 'self'" in r.headers["Content-Security-Policy"] and r.headers["X-Frame-Options"] == "DENY"
    assert "script-src 'self'" in r.headers["Content-Security-Policy"]
    r = await c.get("/desktop", headers={})
    assert "'unsafe-inline'" not in r.headers["Content-Security-Policy"]  # the window keeps its stricter policy


async def test_lan_peer_with_the_right_key_and_loopback_host_is_still_refused(dx):
    path = "/desktop/login?k=" + dx["app"][desktop.DESKTOP_KEY]
    assert await _hit(dx["app"], "GET", path, "192.168.1.5", {"Host": "127.0.0.1:8765"}) == 403
    assert await _hit(dx["app"], "GET", path, "127.0.0.1", {"Host": "127.0.0.1:8765"}) == 302


async def test_connect_reports_nothing_wrong_and_no_phones(c, dx):
    j = await (await c.get("/desktop/api/connect", headers=hdr(c))).json()
    assert j["reach"] is None and j["connected"] == 0


async def test_connect_passes_the_reachability_problem_through(c, dx):
    dx["reach"] = "public"
    assert (await (await c.get("/desktop/api/connect", headers=hdr(c))).json())["reach"] == "public"



async def test_pairing_needs_the_window_open_and_is_announced(aiohttp_client, tmp_path):
    (tmp_path / "index.html").write_text("<title>Couchpad</title>")
    cfg, store, pairing, named = Config(), DeviceStore(tmp_path / "d.json"), PairingState(), []
    app = make_app(cfg, FakeBackend(), store, pairing, tmp_path, window_gate=True, on_paired=named.append,
                   desktop_opts=dict(data_dir=tmp_path))
    c = await aiohttp_client(app, cookie_jar=CookieJar(unsafe=True))
    r = await c.get("/desktop/login", params={"k": app[desktop.DESKTOP_KEY]})
    c.token = re.search(r'name="csrf" content="([^"]+)"', await r.text())[1]
    c.origin = f"http://{c.host}:{c.port}"

    async def attempt(pin):
        ws = await c.ws_connect("/ws")
        await ws.send_json({"t": "pair", "pin": pin, "name": "new"})
        reply = await ws.receive_json()
        await ws.close()
        return reply

    for _ in range(40):  # refused attempts must not count towards the lockout
        assert (await attempt("000000"))["reason"] == "window_closed"
    assert pairing.state == "ok" and not store.list()

    assert (await post(c, "/desktop/api/alive", {})).status == 200
    assert (await attempt(pairing.pin))["t"] == "ok" and named == ["new"]

    await post(c, "/desktop/api/alive", {"closing": True})
    assert (await attempt(pairing.pin))["reason"] == "window_closed"
    cfg.pair_window_only = False
    assert (await attempt(pairing.pin))["t"] == "ok"


async def test_expiry_setting_takes_only_listed_values(c, dx):
    assert (await post(c, "/desktop/api/settings", {"expire_days": 7})).status == 422
    assert (await post(c, "/desktop/api/settings", {"expire_days": True})).status == 422
    j = await (await post(c, "/desktop/api/settings", {"expire_days": 0, "pair_window_only": False})).json()
    assert (j["expire_days"], j["pair_window_only"]) == (0, False)
    assert (dx["cfg"].expire_days, dx["cfg"].pair_window_only) == (0, False)


async def test_the_window_colour_is_saved_and_checked(c, dx):
    assert (await post(c, "/desktop/api/settings", {"theme": "neon"})).status == 422
    assert (await post(c, "/desktop/api/settings", {"theme": ["rose"]})).status == 422
    assert (await (await post(c, "/desktop/api/settings", {"theme": "rose"})).json())["theme"] == "rose"
    assert json.loads((dx["home"] / "config.json").read_text(encoding="utf-8"))["theme"] == "rose"


async def test_update_installs_only_when_asked(c, dx):
    assert (await (await post(c, "/desktop/api/update", {})).json())["latest"] is None
    dx["updater"].found = {"version": "9.0.0"}
    assert (await (await post(c, "/desktop/api/update", {})).json())["latest"] == "9.0.0"
    assert dx["updater"].installed == []
    assert await (await post(c, "/desktop/api/update", {"install": True})).json() == {"installing": "9.0.0"}
    assert dx["updater"].installed == [("setup.exe", True)]
    assert (await (await post(c, "/desktop/api/alive", {})).json())["update"] == "9.0.0"  # the sidebar learns it


async def test_obs_password_is_saved_but_never_sent_back(c, dx):
    r = await post(c, "/desktop/api/settings", {"obs": True, "obs_password": "s3cret", "obs_port": 4460})
    text = await r.text()
    assert r.status == 200 and "s3cret" not in text and json.loads(text)["obs_has_password"] is True
    assert dx["cfg"].obs_password == "s3cret" and dx["cfg"].obs_port == 4460
    assert "s3cret" not in await (await get(c, "/desktop/api/settings")).text()
    assert (await post(c, "/desktop/api/settings", {"obs_port": 0})).status == 422
