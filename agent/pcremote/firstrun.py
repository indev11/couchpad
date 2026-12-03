"""Loopback-only pages: /firstrun (pairing QR), /devices (revoke) and /reach (JSON self-test)."""
import ipaddress
from html import escape
from urllib.parse import urlsplit

import segno
from aiohttp import web

from . import netinfo, qr

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "[::1]", "::1"}

# palette values copied from DESIGN.md; no external assets
CSS = """
:root{--bg:#0f1620;--bg-hi:#1a2532;--glass:#1c2633;--text:#e6ecf3;--muted:#9ba8b8;--accent:#5eaaf7;--on-accent:#04182c;--ok:#7cc48f;--warn:#e2c46b;--bad:#ee8a7a;--line:rgba(255,255,255,.1)}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;background:radial-gradient(120% 80% at 50% 0,var(--bg-hi),var(--bg));color:var(--text);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;display:flex;justify-content:center;padding:32px 16px}
main{width:100%;max-width:520px;display:grid;gap:16px;align-content:start}
h1{font-size:24px;margin:0}h2{font-size:16px;margin:0 0 8px}
p{margin:0;color:var(--muted)}
.card{background:var(--glass);border:1px solid var(--line);border-radius:16px;padding:20px}
.qr{background:#fff;border-radius:12px;padding:12px;width:260px;height:260px;margin:0 auto 16px}
.qr svg{width:100%;height:100%;display:block}
.pin{font:600 36px/1 ui-monospace,Consolas,monospace;letter-spacing:.2em;text-align:center;margin:12px 0}
code{font-family:ui-monospace,Consolas,monospace;font-size:14px;background:rgba(255,255,255,.06);border-radius:6px;padding:2px 6px;word-break:break-all}
pre{margin:8px 0 0;white-space:pre-wrap;word-break:break-all}
ol,ul{margin:8px 0 0;padding-left:20px;color:var(--muted)}
details summary{cursor:pointer;font-weight:600}
a{color:var(--accent)}
button{font:inherit;border:0;border-radius:10px;padding:8px 14px;background:var(--accent);color:var(--on-accent);cursor:pointer}
button.bad{background:transparent;color:var(--bad);border:1px solid var(--bad)}
table{width:100%;border-collapse:collapse}td{padding:10px 0;border-top:1px solid var(--line)}td:last-child{text-align:right}
.small{font-size:14px}
"""


def qr_svg(url: str) -> str:
    return segno.make(url, error="l").svg_inline(scale=6, border=1, dark="#0f1620", light="#ffffff", omitsize=True)


def _page(title: str, body: str, script: str = "") -> str:
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{escape(title)}</title>'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<style>{CSS}</style></head><body><main>{body}</main>"
            + (f"<script>{script}</script>" if script else "") + "</body></html>")


def firewall_steps(port: int) -> str:
    return (
        "<h2>Can't connect?</h2>"
        "<ol><li>Phone and computer must be on the same Wi-Fi. Guest networks often block devices from each other.</li>"
        "<li>Windows: set the network to Private, or tick Private networks in the firewall prompt. "
        "If you clicked Cancel, the firewall keeps a Block rule: delete the Couchpad or python Block rules in "
        "<code>wf.msc</code> (Inbound Rules).</li>"
        "<li>Still blocked? Allow the port once, in Command Prompt as Administrator:"
        f"<pre><code>{escape(netinfo.firewall_hint(port))}</code></pre></li>"
        f"<li>macOS: choose Allow when asked about incoming connections. Linux: <code>sudo ufw allow {port}/tcp</code>.</li>"
        "<li>Try another address from the list above. A VPN or virtual adapter can come first.</li></ol>")


def firstrun_html(url: str, pin: str, qr_svg_text: str, addresses=(), port: int = 8765) -> str:
    alts = "".join(f"<li><code>{escape(a)}</code></li>" for a in addresses[1:])
    other = f'<p class="small">Other addresses if that one does not connect:</p><ul>{alts}</ul>' if alts else ""
    body = (
        "<h1>Pair your phone</h1>"
        '<div class="card"><div class="qr">' + qr_svg_text + "</div>"
        "<p>Scan with the phone camera. It opens Couchpad and pairs by itself.</p>"
        f'<div class="pin" id="pin">{escape(pin)}</div>'
        f'<p>Or open <code>{escape(url)}</code> on the phone and type the PIN.</p>{other}</div>'
        '<div class="card"><p>On iPhone: Share, then Add to Home Screen. Open the app from the icon and enter the PIN once more.</p></div>'
        f'<div class="card"><details><summary>Can\'t connect?</summary>{firewall_steps(port)}</details></div>'
        '<p class="small"><a href="/devices">Paired devices</a></p>')
    script = ("const p=document.getElementById('pin').textContent;"
              "setInterval(async()=>{try{const r=await(await fetch('/reach')).json();if(r.pin!==p)location.reload()}catch(e){}},4000)")
    return _page("Couchpad: pair your phone", body, script)


def devices_html(devices) -> str:
    rows = "".join(
        f'<tr><td>{escape(d.name)}<br><span class="small" style="color:var(--muted)">{escape(d.added[:10])}</span></td>'
        f'<td><button class="bad" data-id="{escape(d.id)}">Revoke</button></td></tr>' for d in devices)
    table = f"<table>{rows}</table>" if rows else "<p>No devices paired.</p>"
    body = f'<h1>Paired devices</h1><div class="card">{table}</div><p class="small"><a href="/firstrun">Pairing QR</a></p>'
    script = ("document.querySelectorAll('button[data-id]').forEach(b=>b.onclick=async()=>{"
              "if(!confirm('Revoke this device?'))return;"
              "await fetch('/devices/'+b.dataset.id+'/revoke',{method:'POST'});location.reload()})")
    return _page("Couchpad: paired devices", body, script)


def _is_loopback(ip: str) -> bool:
    try:
        a = ipaddress.ip_address((ip or "").split("%")[0])
    except ValueError:
        return False
    return (getattr(a, "ipv4_mapped", None) or a).is_loopback


def add_routes(app: web.Application, cfg, store, pairing, addresses=netinfo.lan_addresses) -> None:
    def local(handler):
        # peer must be loopback and Host too (blocks DNS rebinding); POST also needs a same-origin Origin
        async def wrapped(request):
            host = urlsplit("//" + request.headers.get("Host", "")).hostname
            if not _is_loopback(request.remote) or host not in LOOPBACK_HOSTS:
                raise web.HTTPForbidden(text="This page is only available on the computer running Couchpad.")
            origin = request.headers.get("Origin")
            if request.method == "POST" and (origin is None or urlsplit(origin).netloc != request.headers["Host"]):
                raise web.HTTPForbidden(text="cross-origin request refused")
            return await handler(request)
        return wrapped

    def info():
        addrs = addresses() or [netinfo.lan_ip()]
        return addrs, f"http://{addrs[0]}:{cfg.port}", qr.pairing_url(addrs[0], cfg.port, pairing.pin)

    async def firstrun(request):
        addrs, url, pair_url = info()
        return web.Response(text=firstrun_html(url, pairing.pin, qr_svg(pair_url), addrs, cfg.port), content_type="text/html")

    async def reach(request):
        addrs, url, _ = info()
        return web.json_response({"url": url, "addresses": addrs, "port": cfg.port, "pin": pairing.pin})

    async def devices(request):
        return web.Response(text=devices_html(store.list()), content_type="text/html")

    async def revoke(request):
        if not store.revoke(request.match_info["id"]):
            raise web.HTTPNotFound()
        return web.json_response({"ok": True})

    app.router.add_get("/firstrun", local(firstrun))
    app.router.add_get("/reach", local(reach))
    app.router.add_get("/devices", local(devices))
    app.router.add_post("/devices/{id}/revoke", local(revoke))
