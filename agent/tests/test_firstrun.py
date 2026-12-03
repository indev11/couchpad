import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

from pcremote import firstrun
from pcremote.auth import DeviceStore, PairingState
from pcremote.config import Config
from pcremote.server import make_app


def test_firstrun_html_has_url_pin_svg_and_help():
    h = firstrun.firstrun_html("http://192.168.1.5:8765", "123456", firstrun.qr_svg("http://x/#pin=1"),
                               ["192.168.1.5", "10.0.0.4"], 8765)
    assert "http://192.168.1.5:8765" in h and "123456" in h and "<svg" in h
    assert "Can't connect?" in h and "netsh advfirewall" in h and "wf.msc" in h
    assert "10.0.0.4" in h and "src=" not in h and "http://fonts" not in h  # alternates listed, no external assets


def test_html_escapes_device_names():
    class D:
        id, name, added = "ab", "<script>x</script>", "2026-12-03T00:00"
    h = firstrun.devices_html([D()])
    assert "<script>x</script>" not in h and "&lt;script&gt;" in h


@pytest.fixture
def app(tmp_path):
    (tmp_path / "index.html").write_text("<title>Couchpad</title>")
    store = DeviceStore(tmp_path / "d.json")
    return make_app(Config(), None, store, PairingState(), tmp_path), store


async def test_loopback_gets_pages(aiohttp_client, app):
    a, store = app
    c = await aiohttp_client(a)
    r = await c.get("/firstrun")
    assert r.status == 200 and "<svg" in await r.text()
    j = await (await c.get("/reach")).json()
    assert j["url"].startswith("http://") and j["pin"] and j["addresses"]
    assert (await c.get("/devices")).status == 200


async def _hit(a, method, path, ip, headers):
    req = make_mocked_request(method, path, app=a, headers=headers, transport=type(
        "T", (), {"get_extra_info": lambda s, n, d=None: (ip, 5) if n == "peername" else d})())
    match = await a.router.resolve(req)
    req._match_info = match
    handler = match.handler
    for mw in reversed(a.middlewares):
        handler = (lambda m, h: lambda r: m(r, h))(mw, handler)
    try:
        return (await handler(req)).status
    except web.HTTPException as e:
        return e.status


@pytest.mark.parametrize("path", ["/firstrun", "/reach", "/devices"])
async def test_lan_peer_gets_403(app, path):
    assert await _hit(app[0], "GET", path, "192.168.1.5", {"Host": "192.168.1.9:8765"}) == 403
    assert await _hit(app[0], "GET", path, "127.0.0.1", {"Host": "127.0.0.1:8765"}) == 200


async def test_rebinding_host_is_refused(app):
    assert await _hit(app[0], "GET", "/firstrun", "127.0.0.1", {"Host": "evil.example:8765"}) == 403


async def test_revoke_needs_same_origin(aiohttp_client, app):
    a, store = app
    store.add("phone")
    dev = store.list()[0]
    c = await aiohttp_client(a)
    assert (await c.post(f"/devices/{dev.id}/revoke")).status == 403  # no Origin
    assert (await c.post(f"/devices/{dev.id}/revoke", headers={"Origin": "http://evil.example"})).status == 403
    assert store.list()
    host = f"{c.host}:{c.port}"
    assert (await c.post(f"/devices/{dev.id}/revoke", headers={"Origin": f"http://{host}"})).status == 200
    assert not store.list()
