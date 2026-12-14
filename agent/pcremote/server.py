import asyncio
import json
import logging
from html import escape
from pathlib import Path

from urllib.parse import urlsplit

from aiohttp import WSMsgType, web

from . import admin, deck, desktop, netinfo, power, protocol, tls, unlock
from .auth import PairResult
from .curve import MotionCurve
from .macros import MacroError, is_protected, public_view
from .obs import ObsError
from .runner import Busy

log = logging.getLogger("pcremote")
AUTH_TIMEOUT = 10.0
MAX_MSG = 64 * 1024
MAX_SOCKETS = 16
# The installed iOS and Android apps. They still need the PIN or a paired token.
APP_ORIGINS = frozenset({"capacitor://localhost", "http://localhost"})
MACRO_KINDS = frozenset({"macros", "macro_save", "macro_run", "apps", "deck_state"})
EXTRA_KINDS = frozenset({"open_url", "clip", "windows", "window", "mixer", "mix_set", "obs", "obs_do"})
MAX_CLIP = 10000
# What a phone may still reach without HTTPS when it is required: how to set HTTPS up.
PLAIN_PATHS = frozenset({"/setup", "/couchpad-ca.cer"})


def is_loopback(ip: str) -> bool:
    return ip.removeprefix("::ffff:") in ("127.0.0.1", "::1")
# Phone PWA: same CSP as /desktop except inline style attributes (index.html's sprite <svg style=...>);
# ws:/wss: listed because older iOS Safari does not match 'self' for WebSockets.
WEB_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                               "connect-src 'self' ws: wss:; object-src 'none'; base-uri 'none'; form-action 'none'; "
                               "frame-ancestors 'none'",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
HEARTBEAT = 15.0  # pings; closes the socket when pongs stop, so release_all runs after a silent drop


def _clean_name(v) -> str:
    s = v if isinstance(v, str) else ""
    return "".join(c for c in s if c.isprintable())[:40].strip() or "phone"


def _clamp(v, lo, hi):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        return None
    return max(lo, min(hi, float(v)))


async def _auth(ws, store, pairing, cfg, may_pair=lambda: True, on_paired=None, features=lambda: [], secure=False):
    """Return the token of the authenticated device, or None after sending an error."""
    async def fail(reason):
        await ws.send_json({"t": "err", "reason": reason})

    async def ok(token):  # name: a second way to find this PC if its IP address changes
        host = netinfo.hostname().split(".")[0]
        wake = await asyncio.to_thread(netinfo.wake_info)  # may ask Windows, which is slow
        await ws.send_json({"t": "ok", "token": token, "gain": cfg.gain, "accel": cfg.accel, "name": f"{host}.local",
                             "features": features(), **({"wake": wake} if wake else {})})

    try:
        msg = await asyncio.wait_for(ws.receive(), AUTH_TIMEOUT)
    except asyncio.TimeoutError:
        return None
    if msg.type != WSMsgType.TEXT:
        if msg.type == WSMsgType.BINARY:
            await fail("auth_required")
        return None
    try:
        m = json.loads(msg.data)
        kind = m["t"]
    except Exception:
        await fail("auth_required")
        return None
    if kind == "hello":
        tok = m.get("token")
        store.prune(cfg.expire_days)
        device = store.verify(tok)
        if device and (device.tls or not cfg.require_secure):  # an old token may have been seen on the network
            store.touch(tok)
            await ok(tok)
            return tok
        await fail("bad_token")
    elif kind == "pair":
        if not may_pair():  # checked before the PIN, so these attempts reveal and count nothing
            await fail("window_closed")
            return None
        res = pairing.try_pin(m.get("pin"))
        if res is PairResult.OK:
            name = _clean_name(m.get("name"))
            tok = store.add(name, tls=secure)
            if on_paired is not None:
                try:
                    on_paired(name)
                except Exception:  # a failed notification must not fail the pairing
                    log.debug("pair notification failed", exc_info=True)
            await ok(tok)
            return tok
        await fail({PairResult.LOCKED: "locked", PairResult.DISABLED: "pairing_disabled"}.get(res, "wrong_pin"))
    else:
        await fail("auth_required")
    return None


def _dispatch(backend, cmd, curve):
    a = cmd.args
    if cmd.kind == "move":
        backend.move_by(*curve.apply(a["dx"], a["dy"]))
    elif cmd.kind == "button":
        backend.button(a["button"], a["state"])
    elif cmd.kind == "click":
        backend.button(a["button"], "down")
        backend.button(a["button"], "up")
    elif cmd.kind == "scroll":
        dy, dx = round(a["dy"]), round(a["dx"])
        if dy:
            backend.wheel(dy)
        if dx:
            backend.wheel(0, dx)
    elif cmd.kind == "key":
        backend.key(a["key"], a["mods"])
    elif cmd.kind == "text":
        backend.text(a["s"])
    elif cmd.kind == "media":
        backend.media(a["action"])


def make_app(cfg, backend, store, pairing, web_dir: Path, macros=None, runner=None, launcher=None, nowplaying=None,
             desktop_opts: dict | None = None, keep_awake=power.keep_awake,
             is_locked=power.is_locked, admin_in_front=power.admin_in_front, window_gate: bool = False, on_paired=None,
             desk=None, mixer=None, obs=None, refuse_local: bool = False, unlocker=None, certs: Path | None = None,
             local=is_loopback) -> web.Application:
    # refuse_local: admin mode. A program on this PC must not connect as a phone and borrow our rights.
    # desk, mixer, obs: optional extras; a phone only shows controls for what is listed in "features".
    # window_gate: the PIN is only shown in the Couchpad window (not a console), so pairing can require it open.
    tasks: set = set()  # strong refs to running macro tasks
    connected: dict = {}  # device id -> open authenticated sockets (live count in the desktop window)
    launcher = launcher or getattr(runner, "launcher", None)
    sockets: set = set()
    challenges: dict = {}  # socket -> the one-time bytes its next unlock must contain

    def features():
        have = [("open", launcher), ("clip", desk), ("windows", desk), ("leave_admin", desk), ("mixer", mixer), ("obs", obs and cfg.obs), ("unlock", unlocker)]
        return [name for name, ok in have if ok]

    def blocking(f, *a):
        return asyncio.get_running_loop().run_in_executor(None, f, *a)

    def awake():
        try:
            keep_awake(cfg.keep_awake and any(connected.values()))
        except Exception:
            log.debug("keep awake failed", exc_info=True)

    def blocked_plain(request) -> bool:
        return cfg.require_secure and not request.secure and not local(request.remote or "")

    async def ws_handler(request):
        if refuse_local and admin.is_this_computer(request.remote or ""):
            raise web.HTTPForbidden(text="in admin mode only other devices can connect")
        origin = request.headers.get("Origin")
        if origin is not None and origin not in APP_ORIGINS and urlsplit(origin).netloc != request.host:
            raise web.HTTPForbidden(text="cross-origin websocket refused")
        if not netinfo.host_ok(request.headers.get("Host", "")):  # a rebinding name pointing at this PC
            raise web.HTTPForbidden(text="unknown host name refused")
        if len(sockets) >= MAX_SOCKETS:
            raise web.HTTPServiceUnavailable(text="too many connections")
        ws = web.WebSocketResponse(max_msg_size=MAX_MSG, heartbeat=HEARTBEAT)
        await ws.prepare(request)
        sockets.add(ws)
        curve = MotionCurve(cfg.gain, cfg.accel)
        token = dev_id = None
        try:
            may_pair = lambda: not (window_gate and cfg.pair_window_only) or app[desktop.WINDOW_KEY]()
            token = await _auth(ws, store, pairing, cfg, may_pair, on_paired, features, request.secure)
            if token is None:
                return ws
            dev_id = getattr(store.verify(token), "id", None)
            if dev_id is not None:
                connected[dev_id] = connected.get(dev_id, 0) + 1
                awake()
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                if not store.verify(token):
                    await ws.send_json({"t": "err", "reason": "revoked"})
                    break
                if blocked_plain(request):  # HTTPS was made compulsory while this phone was connected
                    break
                try:
                    await _handle(ws, msg.data, curve)
                except Exception:  # one bad message must never kill the socket
                    log.debug("bad message", exc_info=True)
        finally:
            sockets.discard(ws)
            challenges.pop(ws, None)
            if dev_id is not None:
                connected[dev_id] -= 1
                awake()
            if token is not None:
                try:
                    store.touch(token)
                except OSError:
                    log.debug("last seen not saved", exc_info=True)
                try:
                    backend.release_all()
                except Exception:
                    log.exception("release_all failed")
            await ws.close()
        return ws

    async def _handle(ws, raw, curve):
        try:
            m = json.loads(raw)
            kind = m.get("t") if isinstance(m, dict) else None
        except ValueError:
            return
        if kind == "ping":  # the phone checks that the link is still alive
            await _pong(ws)
        elif kind == "leave_admin" and desk is not None:
            await blocking(desk.leave_admin)
            await _pong(ws)  # says at once whether input gets through again
        elif kind == "unlock_challenge" and unlocker is not None:
            challenges[ws] = unlocker.challenge()
            await ws.send_json({"t": "unlock_challenge", "c": unlock.b64(challenges[ws]), **unlocker.public})
        elif kind == "unlock" and unlocker is not None:
            task = asyncio.create_task(_unlock(ws, challenges.pop(ws, None), m.get("data")))
            tasks.add(task)
            task.add_done_callback(tasks.discard)
        elif kind == "devices":
            await ws.send_json({"t": "devices", "list": [
                {"name": d.name, "added": d.added, "seen": d.seen} for d in store.list()]})
        elif kind == "nowplaying":
            await _nowplaying(ws)
        elif kind == "spotify":
            await _spotify(ws, m)
        elif kind in EXTRA_KINDS:
            await _extra(ws, kind, m)
        elif kind in MACRO_KINDS and macros is not None and runner is not None:
            await _macro(ws, kind, m)
        elif kind == "settings":
            g, a = _clamp(m.get("gain"), 0.1, 5.0), _clamp(m.get("accel"), 0.0, 0.5)
            if g is not None:
                curve.gain = g
            if a is not None:
                curve.accel = a
        else:
            cmd = protocol.parse(raw)
            if cmd:
                _dispatch(backend, cmd, curve)

    async def _pong(ws):
        blocked = "locked" if is_locked() else "admin" if admin_in_front() else None  # input would be dropped
        secure = getattr(backend, "secure", False)
        if secure:
            backend.watch(power.input_desktop(), blocked == "locked")
        reach = blocked == "locked" and secure  # input gets through all the same
        if reach:
            backend.ready()  # have the helper up before the first tap
        await ws.send_json({"t": "pong", **({blocked: True} if blocked else {}), **({"input": True} if reach else {})})

    async def _unlock(ws, challenge, data):
        try:
            if challenge is None or not isinstance(data, str):
                why = "invalid"
            elif not is_locked():
                why = "not_locked"
            else:
                why = unlocker.start(challenge, data)
            if why is None:  # did Windows take the password?
                why = "wrong"
                for _ in range(20):
                    await asyncio.sleep(0.5)
                    if not is_locked():
                        why = None
                        break
        except Exception:
            log.debug("unlock failed", exc_info=True)
            why = "failed"
        try:
            await ws.send_json({"t": "unlock_done", "ok": why is None, **({"why": why} if why else {})})
        except Exception:  # phone went away
            pass

    async def _nowplaying(ws):
        info = await asyncio.get_running_loop().run_in_executor(None, nowplaying.get) if nowplaying else None
        await ws.send_json({"t": "nowplaying", **(info or {"none": True})})

    async def _spotify(ws, m):
        act, ok = m.get("act"), False
        try:
            if launcher is not None and (act == "open" or (act == "search" and isinstance(m.get("q"), str))):
                await asyncio.get_running_loop().run_in_executor(
                    None, launcher.open_spotify, m.get("q") if act == "search" else None)
                ok = True
        except Exception:  # bad query, Spotify not installed
            log.debug("spotify launch failed", exc_info=True)
        await ws.send_json({"t": "spotify_done", "ok": ok})

    async def _extra(ws, kind, m):
        if kind in ("open_url", "clip"):
            ok = False
            try:
                if kind == "open_url" and launcher is not None:
                    await blocking(launcher.open_url, m.get("url"))  # http and https only
                    ok = True
                elif kind == "clip" and desk is not None:
                    text = m.get("s")
                    ok = isinstance(text, str) and 0 < len(text) <= MAX_CLIP and await blocking(desk.set_clipboard, text)
            except Exception:
                log.debug("send to PC failed", exc_info=True)
            await ws.send_json({"t": "sent", "what": kind, "ok": ok})
        elif kind in ("windows", "window") and desk is not None:
            rows = await blocking(desk.windows)
            if kind == "window":
                act, wid = m.get("act"), m.get("id")
                row = next((r for r in rows if r["id"] == wid), None)  # only windows from the list, never any handle
                ok = bool(row and act in ("focus", "close") and not row["admin"] and await blocking(getattr(desk, act), wid))
                if act == "close":
                    await asyncio.sleep(0.4)  # let it disappear before listing again
                rows = await blocking(desk.windows)
                await ws.send_json({"t": "windows", "list": rows, "ok": ok})
            else:
                await ws.send_json({"t": "windows", "list": rows})
        elif kind in ("mixer", "mix_set") and mixer is not None:
            if kind == "mix_set":
                rid, vol, muted = m.get("id"), _clamp(m.get("volume"), 0, 100), m.get("muted")
                if isinstance(rid, str):
                    await blocking(mixer.set, rid, None if vol is None else round(vol), muted if isinstance(muted, bool) else None)
            if kind == "mixer" or "muted" in m:  # a dragged slider already shows its value
                await ws.send_json({"t": "mixer", "rows": await blocking(mixer.rows)})
        elif kind in ("obs", "obs_do") and obs is not None and cfg.obs:
            try:
                if kind == "obs_do":
                    await obs.act(m.get("act"), m.get("scene"))
                    await asyncio.sleep(0.2)
                await ws.send_json({"t": "obs", **await obs.status()})
            except ObsError as e:
                await ws.send_json({"t": "obs", "error": str(e)})

    # ponytail: macros.load/save/button do sync file IO on the event loop; tiny file, so fine. Move to an executor if it ever grows.
    async def _macro(ws, kind, m):
        try:
            await _macro_inner(ws, kind, m)
        except Exception:  # every request gets an answer
            log.debug("macro request failed", exc_info=True)
            await ws.send_json({"t": "macro_err", "reason": "error"})

    async def _macro_inner(ws, kind, m):
        if kind == "macros":
            await ws.send_json(await _grid(macros.load()))
        elif kind == "deck_state":
            await ws.send_json({"t": "deck_state", **await _deck_state()})
        elif kind == "apps":
            apps = await asyncio.get_running_loop().run_in_executor(None, launcher.list_apps)
            await ws.send_json({"t": "apps", "list": [{"id": a["id"], "name": a["name"]} for a in apps]})
        elif kind == "macro_save":
            await ws.send_json(await _save(m.get("pages"), m.get("rev")))
        else:
            await _run(ws, m)

    async def _grid(loaded):
        return {"t": "macros", **public_view(loaded)}

    async def _deck_state():
        """Only what Windows and OBS really report; a key with no entry shows no state."""
        async def ask(f):
            try:
                return await blocking(f)
            except Exception:
                log.debug("deck state unavailable", exc_info=True)
        out = {}
        if mixer is not None and (rows := await ask(mixer.rows)):
            out["muted"] = rows[0]["muted"]
        if nowplaying and (info := await ask(nowplaying.get)):
            out["playing"] = info["playing"]
        if desk is not None and (wins := await ask(desk.windows)):
            names = {w["app"].lower() for w in wins}
            out["running"] = await ask(lambda: deck.running(macros.load().pages, launcher, names)) or []
        if obs is not None and cfg.obs:
            try:
                out["obs"] = await obs.status()
            except ObsError:
                pass
        return out

    async def _save(pages, rev):
        if not isinstance(pages, list) or not isinstance(rev, str):
            return {"t": "macro_err", "reason": "invalid"}
        try:
            return await _grid(macros.save(pages, rev))
        except MacroError as e:  # reason only: details may sit near command text
            err = {"t": "macro_err", "reason": e.reason}
            if e.reason == "stale":
                err["current"] = await _grid(macros.load())
            return err
        except Exception:
            log.debug("macro_save failed", exc_info=True)
            return {"t": "macro_err", "reason": "invalid"}

    async def _run(ws, m):
        bid = m.get("id")
        button = macros.button(bid) if isinstance(bid, str) else None
        if button is None:
            await ws.send_json({"t": "macro_err", "reason": "not_found"})
        elif is_protected(button) and m.get("confirm") is not True:
            await ws.send_json({"t": "macro_err", "reason": "confirm_required"})
        elif runner.running is not None:
            await ws.send_json({"t": "macro_err", "reason": "busy", "running": runner.running})
        else:
            task = asyncio.create_task(_run_task(ws, button))
            tasks.add(task)
            task.add_done_callback(tasks.discard)

    async def _run_task(ws, button):
        try:
            try:
                r = await runner.run(button)
                out = {"t": "macro_done", "id": button["id"], "ok": r.ok, "step": r.step, "error": r.error}
            except Busy as e:
                out = {"t": "macro_err", "reason": "busy", "running": e.running}
            except asyncio.CancelledError:
                raise
            except Exception:
                log.debug("macro failed", exc_info=True)
                out = {"t": "macro_done", "id": button["id"], "ok": False, "step": None, "error": "error"}
            await ws.send_json(out)
        except asyncio.CancelledError:
            raise
        except Exception:  # phone went away
            pass

    async def _cancel_tasks(app):
        for t in list(tasks):
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def index(request):
        return web.FileResponse(web_dir / "index.html")

    @web.middleware
    async def lan_guard(request, handler):
        if not cfg.allow_public and not netinfo.is_private_peer(request.remote or ""):
            log.warning("refused non-LAN peer %s (set allow_public in config.json to allow)", request.remote)
            raise web.HTTPForbidden(text="Couchpad only answers devices on your home network.")
        if blocked_plain(request) and request.path not in PLAIN_PATHS:
            if request.path == "/":
                raise web.HTTPFound("/setup")
            raise web.HTTPForbidden(text="Couchpad needs HTTPS. Open /setup on this address.")
        return await handler(request)

    async def setup_page(request):
        host = request.headers.get("Host", "")
        if certs is None or not netinfo.host_ok(host):
            raise web.HTTPNotFound()
        name = host.rsplit(":", 1)[0] if not host.endswith("]") else host
        html = (web_dir / "setup.html").read_text(encoding="utf-8")
        return web.Response(content_type="text/html", text=html.replace("__URL__", escape(f"https://{name}:{cfg.tls_port}/"))
                            .replace("__FINGERPRINT__", tls.fingerprint(certs)))

    async def ca_file(request):
        if certs is None:
            raise web.HTTPNotFound()
        return web.Response(body=tls.ca_der(certs), content_type="application/x-x509-ca-cert",
                            headers={"Content-Disposition": 'attachment; filename="couchpad-ca.cer"'})

    async def web_headers(request, response):
        if request.path != "/ws":
            for k, v in WEB_HEADERS.items():
                response.headers.setdefault(k, v)  # /desktop sets its stricter CSP first

    app = web.Application(middlewares=[lan_guard])
    app.on_response_prepare.append(web_headers)
    app.on_shutdown.append(_cancel_tasks)
    app.router.add_get("/ws", ws_handler)
    app.router.add_get("/", index)
    app.router.add_get("/setup", setup_page)
    app.router.add_get("/couchpad-ca.cer", ca_file)
    desktop.add_routes(app, cfg, store, pairing, macros=macros, launcher=launcher, backend=backend,
                       connected=connected, on_settings=awake, certs=certs,
                       unlock_key=unlock.fingerprint(unlocker.public) if unlocker else None, **(desktop_opts or {}))
    app.router.add_static("/", web_dir, follow_symlinks=False)
    return app
