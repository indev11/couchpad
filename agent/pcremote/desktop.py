"""The PC-side Couchpad window: /desktop (static app in desktop/) and its JSON API under /desktop/api.

Only the computer itself may use any of it: loopback peer AND loopback Host header (blocks DNS rebinding).
API calls also need the per-process CSRF token from the served page; state changes also need a same-origin
Origin and a JSON body under MAX_BODY. This is where command steps may be authored, so every guard matters.
"""
import asyncio
import hmac
import ipaddress
import json
import os
import re
import secrets
import sys
import time
from pathlib import Path

import segno
from aiohttp import web

from . import __version__, autostart as autostart_mod, netinfo, qr, tls, update
from .config import appdata_dir, THEMES
from .macros import MacroError
from .protocol import KEY_NAMES

DESKTOP_DIR = (Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]) / "desktop"
HOST_RE = re.compile(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::\d{1,5})?")  # exact loopback Host only (DNS rebinding)
COOKIE = "couchpad_desktop"
KEY_FILE = "desktop.key"
DESKTOP_KEY = web.AppKey("desktop_key", str)
PUBLISH_KEY = web.AppKey("publish_key", object)
THEME_HOOKS = web.AppKey("couchpad_theme_hooks", list)
WINDOW_KEY = web.AppKey("window_open", object)
BUSY_KEY = web.AppKey("phones_connected", object)
UPDATE_KEY = web.AppKey("newer_version", object)
WINDOW_TTL = 75.0  # a minimised window's timers may be slowed to once a minute
EXPIRE_DAYS = (0, 30, 90, 365)
SECTIONS = ("connect", "phones", "macros", "settings")
REFUSAL = ("<!doctype html><meta charset=utf-8><title>Couchpad</title><p>Open this window from the Couchpad tray icon "
           "(Open Couchpad), or run <code>python -m pcremote desktop</code>.</p>")
CSRF_HEADER = "X-Couchpad-CSRF"
MAX_BODY = 256 * 1024
SAFE = {"GET", "HEAD"}
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                               "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; "
                               "frame-ancestors 'none'",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
TYPES = {".js": "text/javascript", ".css": "text/css"}
SETTING_KEYS = {"autostart", "fullscreen_key", "gain", "accel", "keep_awake", "pair_window_only", "expire_days", "theme", "auto_update", "update_check",
                "obs", "obs_port", "obs_password", "require_secure"}


def qr_svg(url: str) -> str:
    return segno.make(url, error="l").svg_inline(scale=6, border=1, dark="#0f1620", light="#ffffff", omitsize=True)


def is_loopback(ip: str) -> bool:
    try:
        a = ipaddress.ip_address((ip or "").split("%")[0])
    except ValueError:
        return False
    return (getattr(a, "ipv4_mapped", None) or a).is_loopback


def _num(v, lo, hi):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi


def _err(status: int, error: str, detail: str = "", **extra):
    return web.json_response({"error": error, "detail": detail, **extra}, status=status)


async def _body(request) -> dict:
    if request.content_length is not None and request.content_length > MAX_BODY:
        raise web.HTTPRequestEntityTooLarge(max_size=MAX_BODY, actual_size=request.content_length)
    buf = bytearray()
    while chunk := await request.content.read(65536):
        buf += chunk
        if len(buf) > MAX_BODY:
            raise web.HTTPRequestEntityTooLarge(max_size=MAX_BODY, actual_size=len(buf))
    try:
        data = json.loads(buf.decode("utf-8"))
    except (ValueError, RecursionError):
        raise web.HTTPBadRequest(text="bad json") from None
    if not isinstance(data, dict):
        raise web.HTTPBadRequest(text="bad json")
    return data


def refusal() -> web.HTTPForbidden:
    return web.HTTPForbidden(text=REFUSAL, content_type="text/html")


def guard(handler, token: str, session: str, mode: str):
    """mode: "login" (key checked by the handler), "page" (needs the session cookie), "api" (cookie and CSRF header)."""
    async def wrapped(request):
        try:
            host = request.headers.get("Host", "")
            if not is_loopback(request.remote) or not HOST_RE.fullmatch(host):
                raise web.HTTPForbidden(text="This page is only available on the computer running Couchpad.")
            if request.method not in SAFE and request.headers.get("Origin") != f"http://{host}":
                raise web.HTTPForbidden(text="cross-origin request refused")
            if mode != "login":
                sent = request.cookies.get(COOKIE, "").encode("utf-8", "replace")
                if not hmac.compare_digest(sent, session.encode()):
                    raise refusal()
            if mode == "api":
                sent = request.headers.get(CSRF_HEADER, "").encode("utf-8", "replace")
                if not hmac.compare_digest(sent, token.encode()):
                    raise web.HTTPForbidden(text="missing or wrong CSRF token")
                if request.method not in SAFE and request.content_type != "application/json":
                    raise web.HTTPUnsupportedMediaType(text="JSON only")
            resp = await handler(request)
        except web.HTTPException as e:
            e.headers.update(HEADERS)
            raise
        resp.headers.update(HEADERS)
        return resp
    return wrapped


def read_key(data_dir: Path | None = None) -> str | None:
    """The running instance's launch key (tray and `python -m pcremote desktop` use it to open the window)."""
    try:
        return (data_dir or appdata_dir()).joinpath(KEY_FILE).read_text(encoding="ascii").strip() or None
    except OSError:
        return None

def add_routes(app: web.Application, cfg, store, pairing, *, macros=None, launcher=None, backend=None, unlock_key: str | None = None,
               connected=None, addresses=netinfo.lan_addresses, autostart=autostart_mod, open_path=None,
               data_dir: Path | None = None, desktop_dir: Path = DESKTOP_DIR, reach=None, on_settings=None, networks=None,
               updater=update, certs: Path | None = None) -> None:
    token = secrets.token_urlsafe(32)  # CSRF, embedded in the page
    key = secrets.token_urlsafe(32)  # launch key, written to the data folder for the tray and the CLI
    session = secrets.token_urlsafe(32)  # HttpOnly cookie set by /desktop/login
    app[DESKTOP_KEY] = key
    app[THEME_HOOKS] = hooks = []  # called with the new colour name (the tray icon)
    connected = connected if connected is not None else {}
    app[BUSY_KEY] = lambda: any(connected.values())
    app[UPDATE_KEY] = found = {"latest": None}  # filled by update.watch and by "Check for updates"
    run = lambda f, *a: asyncio.get_running_loop().run_in_executor(None, f, *a)
    window = {"at": None}  # last heartbeat from the open window
    app[WINDOW_KEY] = lambda: window["at"] is not None and time.monotonic() - window["at"] < WINDOW_TTL

    async def alive(request):
        window["at"] = None if (await _body(request)).get("closing") is True else time.monotonic()
        return web.json_response({"ok": True, "update": found["latest"], "can_install": updater.can_install()})

    def home() -> Path:
        return data_dir or appdata_dir()

    def opener(path):
        if open_path is not None:
            return open_path(path)
        from .tray import open_file
        return open_file(path)

    def publish_key():
        """Call only once the port is ours: a second launch must not overwrite the running instance's key."""
        path = home() / KEY_FILE
        path.write_text(key, encoding="ascii")  # %APPDATA% is private to the user; chmod for macOS/Linux
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

    app[PUBLISH_KEY] = publish_key

    async def login(request):
        if not hmac.compare_digest(request.query.get("k", "").encode("utf-8", "replace"), key.encode()):
            raise refusal()
        to = request.query.get("to")
        resp = web.HTTPFound("/desktop" + (f"#{to}" if to in SECTIONS else ""))  # the key leaves the address bar
        resp.set_cookie(COOKIE, session, httponly=True, samesite="Strict", path="/")
        raise resp

    # ---- page and static files ----
    async def page(request):
        html = (desktop_dir / "index.html").read_text(encoding="utf-8").replace("__CSRF__", token).replace("__THEME__", cfg.theme)
        return web.Response(text=html, content_type="text/html")

    async def static(request):
        f = desktop_dir / request.match_info["name"]
        if not f.is_file():
            raise web.HTTPNotFound()
        return web.Response(body=f.read_bytes(), content_type=TYPES[f.suffix])

    # ---- connect ----
    program = netinfo.process_image()
    check = reach or (lambda ip, port: netinfo.reachability(ip, port, program))
    reach_cache = {"at": 0.0, "ip": None, "value": None}

    async def problem(ip):
        # The window polls every 3 s and the check starts PowerShell: reuse the answer for 15 s.
        if reach is not None or ip != reach_cache["ip"] or time.monotonic() - reach_cache["at"] > 15:
            reach_cache.update(ip=ip, at=time.monotonic(), value=await run(check, ip, cfg.port))
        return reach_cache["value"]

    async def connect_view():
        addrs = await run(addresses) or [netinfo.lan_ip()]
        # Adapter names and kinds, so the window can say which address is the VPN's.
        nets = await run(networks or netinfo.networks) if networks or addresses is netinfo.lan_addresses else []
        labels = {n["ip"]: {"name": n["name"], "kind": n["kind"]} for n in nets}
        live = sum(n > 0 for n in connected.values())
        secure, url = None, qr.pairing_url(addrs[0], cfg.port, pairing.pin, unlock_key)
        if certs is not None:
            secure = {"on": cfg.require_secure, "url": f"https://{addrs[0]}:{cfg.tls_port}",
                      "setup": f"http://{addrs[0]}:{cfg.port}/setup", "fingerprint": tls.fingerprint(certs)}
            if cfg.require_secure:
                url = qr.pairing_url(addrs[0], cfg.tls_port, pairing.pin, unlock_key, "https")
        return {"pin": pairing.pin, "pairing": pairing.state, "port": cfg.port, "addresses": addrs, "url": secure["url"] if secure and secure["on"] else f"http://{addrs[0]}:{cfg.port}",
                "secure": secure, "qr": qr_svg(url), "firewall": netinfo.firewall_hint(cfg.port, program),
                "connected": live, "reach": None if live else await problem(addrs[0]), "labels": labels,
                "vpn": next((n["name"] for n in nets if n["kind"] == "vpn"), None)}

    async def connect(request):
        return web.json_response(await connect_view())

    async def new_pin(request):
        pairing.rotate()
        return web.json_response(await connect_view())

    # ---- phones ----
    def devices_view():
        store.prune(cfg.expire_days)
        rows = [{"id": d.id, "name": d.name, "added": d.added, "seen": d.seen, "connected": connected.get(d.id, 0) > 0}
                for d in store.list()]
        return {"devices": rows, "connected": sum(r["connected"] for r in rows)}

    async def devices(request):
        return web.json_response(devices_view())

    async def revoke(request):
        dev = (await _body(request)).get("id")
        if not isinstance(dev, str) or not store.revoke(dev):
            return _err(404, "not_found", "No such phone.")
        return web.json_response(devices_view())

    # ---- macros (full view: command steps included; this never goes to /ws) ----
    def macros_view(loaded):
        return {"pages": loaded.pages, "rev": loaded.rev, "readonly": loaded.readonly,
                "warning": loaded.warning, "path": str(macros.path)}

    async def get_macros(request):
        if macros is None:
            raise web.HTTPNotFound()
        return web.json_response(macros_view(macros.load()))

    async def save_macros(request):
        if macros is None:
            raise web.HTTPNotFound()
        body = await _body(request)
        pages, rev = body.get("pages"), body.get("rev")
        if not isinstance(pages, list) or not isinstance(rev, str):
            return _err(422, "invalid", "pages and rev are required")
        try:
            return web.json_response(macros_view(macros.save(pages, rev, trusted=True)))
        except MacroError as e:
            if e.reason == "stale":
                return _err(409, "stale", "macros.json changed on the PC", current=macros_view(macros.load()))
            status = {"readonly": 423, "write_failed": 500}.get(e.reason, 422)
            return _err(status, e.reason, e.detail)

    async def apps(request):
        rows = await run(launcher.list_apps) if launcher is not None else []
        return web.json_response({"apps": [{"id": a["id"], "name": a["name"]} for a in rows]})

    async def open_thing(request):
        target = (await _body(request)).get("target")
        if target == "macros" and macros is not None:
            macros.load()  # creates the file with the defaults if it is missing
            path = macros.path
        elif target == "data":
            path = home()
        else:
            return _err(422, "invalid", "unknown target")
        await run(opener, path)
        return web.json_response({"ok": True})

    # ---- settings ----
    def settings_view():
        return {"autostart": autostart.is_enabled(), "fullscreen_key": cfg.fullscreen_key, "gain": cfg.gain,
                "accel": cfg.accel, "allow_public": cfg.allow_public, "require_secure": cfg.require_secure, "keep_awake": cfg.keep_awake, "version": __version__,
                "pair_window_only": cfg.pair_window_only, "expire_days": cfg.expire_days,
                "data_dir": str(home()), "keys": sorted(KEY_NAMES), "theme": cfg.theme, "auto_update": cfg.auto_update,
                "update_check": cfg.update_check,
                "obs": cfg.obs, "obs_port": cfg.obs_port, "obs_has_password": bool(cfg.obs_password)}

    async def get_settings(request):
        return web.json_response(settings_view())

    async def put_settings(request):
        body = await _body(request)
        fk = body.get("fullscreen_key")
        if (not body or set(body) - SETTING_KEYS
                or any(k in body and not isinstance(body[k], bool) for k in ("autostart", "keep_awake", "pair_window_only", "auto_update", "update_check", "obs", "require_secure"))
                or ("expire_days" in body and not (type(body["expire_days"]) is int and body["expire_days"] in EXPIRE_DAYS))
                or ("fullscreen_key" in body and not (isinstance(fk, str) and fk in KEY_NAMES))
                or ("theme" in body and not (isinstance(body["theme"], str) and body["theme"] in THEMES))
                or ("obs_port" in body and not (type(body["obs_port"]) is int and 1 <= body["obs_port"] <= 65535))
                or ("obs_password" in body and not (isinstance(body["obs_password"], str) and len(body["obs_password"]) <= 200))
                or ("gain" in body and not _num(body["gain"], 0.1, 5.0))
                or ("accel" in body and not _num(body["accel"], 0.0, 0.5))):
            return _err(422, "invalid", "unknown setting or value out of range")
        changes = {k: float(body[k]) if k in ("gain", "accel") else body[k]
                   for k in SETTING_KEYS - {"autostart"} if k in body}
        if changes.get("require_secure") and certs is None:
            return _err(409, "no_https", "HTTPS did not start on this PC, so it cannot be required.")
        if changes:
            path = home() / "config.json"
            try:
                data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            except (OSError, ValueError):
                data = None
            if not isinstance(data, dict):
                return _err(409, "config_unreadable", f"{path} is not valid JSON. Fix or delete it, then try again.")
            data.update(changes)
            tmp = path.with_suffix(".tmp")
            try:
                tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
                os.replace(tmp, path)
            except OSError:
                tmp.unlink(missing_ok=True)
                return _err(500, "write_failed", f"Could not write {path}.")
            for k, v in changes.items():
                setattr(cfg, k, v)
            if "fullscreen_key" in changes and hasattr(backend, "fullscreen_key"):
                backend.fullscreen_key = changes["fullscreen_key"]
            if "theme" in changes:
                for hook in hooks:
                    hook(changes["theme"])
            if "keep_awake" in changes and on_settings is not None:
                on_settings()
        if "autostart" in body:
            try:
                await run(autostart.enable if body["autostart"] else autostart.disable)
            except Exception:
                return _err(500, "autostart_failed", "Could not change the startup shortcut.")
        return web.json_response(settings_view())

    # ---- update ----
    async def check_update(request):
        wanted = (await _body(request)).get("install") is True
        try:
            release = await run(updater.check)
            found["latest"] = release["version"] if release else None
            if not release:
                return web.json_response({"current": __version__, "latest": None})
            if not (wanted and updater.can_install()):
                return web.json_response({"current": __version__, "latest": release["version"],
                                          "can_install": updater.can_install()})
            path = await run(updater.download, release)
            await run(updater.install, path, True)  # asked from the window: bring the window back
        except ValueError as e:
            return _err(502, "bad_release", f"Not installed: {e}.")
        except Exception:
            return _err(502, "unreachable", "Could not reach GitHub, or the update could not start.")
        return web.json_response({"installing": release["version"]})

    # ---- old loopback pages now live inside the window ----
    def redirect(to):
        async def h(request):
            raise web.HTTPFound(to)
        return h

    g = lambda h: guard(h, token, session, "page")
    a = lambda h: guard(h, token, session, "api")
    r = app.router
    r.add_get("/desktop/login", guard(login, token, session, "login"))
    r.add_get("/firstrun", g(redirect("/desktop#connect")))
    r.add_get("/devices", g(redirect("/desktop#phones")))
    r.add_get("/desktop", g(page))
    r.add_get(r"/desktop/{name:[a-z][a-z0-9-]*\.(?:js|css)}", g(static))
    r.add_post("/desktop/api/alive", a(alive))
    r.add_get("/desktop/api/connect", a(connect))
    r.add_post("/desktop/api/pin", a(new_pin))
    r.add_get("/desktop/api/devices", a(devices))
    r.add_post("/desktop/api/revoke", a(revoke))
    r.add_get("/desktop/api/macros", a(get_macros))
    r.add_post("/desktop/api/macros", a(save_macros))
    r.add_get("/desktop/api/apps", a(apps))
    r.add_post("/desktop/api/open", a(open_thing))
    r.add_get("/desktop/api/settings", a(get_settings))
    r.add_post("/desktop/api/settings", a(put_settings))
    r.add_post("/desktop/api/update", a(check_update))
