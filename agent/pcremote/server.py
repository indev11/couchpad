import asyncio
import json
import logging
from pathlib import Path

from urllib.parse import urlsplit

from aiohttp import WSMsgType, web

from . import protocol
from .auth import PairResult
from .curve import MotionCurve

log = logging.getLogger("pcremote")
AUTH_TIMEOUT = 10.0
MAX_MSG = 64 * 1024
HEARTBEAT = 15.0  # pings; closes the socket when pongs stop, so release_all runs after a silent drop


def _clean_name(v) -> str:
    s = v if isinstance(v, str) else ""
    return "".join(c for c in s if c.isprintable())[:40].strip() or "phone"


def _clamp(v, lo, hi):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        return None
    return max(lo, min(hi, float(v)))


async def _auth(ws, store, pairing, cfg):
    """Return the token of the authenticated device, or None after sending an error."""
    async def fail(reason):
        await ws.send_json({"t": "err", "reason": reason})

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
        if store.verify(tok):
            await ws.send_json({"t": "ok", "token": tok, "gain": cfg.gain, "accel": cfg.accel})
            return tok
        await fail("bad_token")
    elif kind == "pair":
        res = pairing.try_pin(m.get("pin"))
        if res is PairResult.OK:
            tok = store.add(_clean_name(m.get("name")))
            await ws.send_json({"t": "ok", "token": tok, "gain": cfg.gain, "accel": cfg.accel})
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
        backend.wheel(round(a["dy"]))
    elif cmd.kind == "key":
        backend.key(a["key"], a["mods"])
    elif cmd.kind == "text":
        backend.text(a["s"])
    elif cmd.kind == "media":
        backend.media(a["action"])


def make_app(cfg, backend, store, pairing, web_dir: Path) -> web.Application:
    async def ws_handler(request):
        origin = request.headers.get("Origin")
        if origin is not None and urlsplit(origin).netloc != request.host:
            raise web.HTTPForbidden(text="cross-origin websocket refused")
        ws = web.WebSocketResponse(max_msg_size=MAX_MSG, heartbeat=HEARTBEAT)
        await ws.prepare(request)
        curve = MotionCurve(cfg.gain, cfg.accel)
        token = None
        try:
            token = await _auth(ws, store, pairing, cfg)
            if token is None:
                return ws
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                if not store.verify(token):
                    await ws.send_json({"t": "err", "reason": "revoked"})
                    break
                try:
                    await _handle(ws, msg.data, curve)
                except Exception:  # one bad message must never kill the socket
                    log.debug("bad message", exc_info=True)
        finally:
            if token is not None:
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
        if kind == "devices":
            await ws.send_json({"t": "devices", "list": [
                {"name": d.name, "added": d.added} for d in store.list()]})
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

    async def index(request):
        return web.FileResponse(web_dir / "index.html")

    app = web.Application()
    app.router.add_get("/ws", ws_handler)
    app.router.add_get("/", index)
    app.router.add_static("/", web_dir, follow_symlinks=False)
    return app
