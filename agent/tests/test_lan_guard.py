import http.server
import threading

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

from pcremote import __main__ as cli
from pcremote import config, netinfo
from pcremote.auth import DeviceStore, PairingState
from pcremote.config import Config
from pcremote.server import make_app


@pytest.mark.parametrize("ip,ok", [
    ("192.168.1.5", True), ("10.0.0.2", True), ("172.20.1.1", True), ("127.0.0.1", True),
    ("169.254.3.4", True), ("100.64.0.1", True), ("100.127.255.255", True), ("100.128.0.1", False), ("100.63.255.255", False), ("8.8.8.8", False), ("172.32.0.1", False), ("::1", True), ("fe80::1", True),
    ("fe80::1%eth0", True), ("::ffff:192.168.1.5", True), ("::ffff:8.8.8.8", False),
    ("2001:4860:4860::8888", False), ("0.0.0.0", False), ("", False), ("nonsense", False),
])
def test_is_private_peer(ip, ok):
    assert netinfo.is_private_peer(ip) is ok


class _T:  # minimal transport carrying a peer address
    def __init__(self, ip): self.ip = ip
    def get_extra_info(self, name, default=None): return (self.ip, 5555) if name == "peername" else default


async def _hit(app, path, ip):
    """Run a request through the app's real middleware chain with a spoofed peer."""
    req = make_mocked_request("GET", path, app=app, headers={"Host": "192.168.1.9:8765"}, transport=_T(ip))
    match = await app.router.resolve(req)
    req._match_info = match
    handler = match.handler
    for mw in reversed(app.middlewares):
        handler = (lambda m, h: lambda r: m(r, h))(mw, handler)
    try:
        return (await handler(req)).status
    except web.HTTPException as e:
        return e.status


@pytest.fixture
def mkapp(tmp_path):
    (tmp_path / "index.html").write_text("<h1>hi</h1>")

    def f(**kw):
        return make_app(Config(**kw), None, DeviceStore(tmp_path / "d.json"), PairingState(), tmp_path)
    return f


@pytest.mark.parametrize("path", ["/", "/ws"])
async def test_public_peer_gets_403(mkapp, path):
    assert await _hit(mkapp(), path, "8.8.8.8") == 403


async def test_lan_peer_passes_the_guard(mkapp):
    assert await _hit(mkapp(), "/", "192.168.1.5") == 200
    assert await _hit(mkapp(), "/ws", "192.168.1.5") != 403


async def test_allow_public_lets_public_peer_through(mkapp):
    assert await _hit(mkapp(allow_public=True), "/", "8.8.8.8") == 200


def test_allow_public_config_key(tmp_path):
    p = tmp_path / "c.json"
    assert config.load(p).allow_public is False
    p.write_text('{"allow_public": true}')
    assert config.load(p).allow_public is True


def test_second_launch_says_already_running_and_exits_0(tmp_path, monkeypatch, capsys):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"<title>Couchpad</title>")
        def log_message(self, *a): pass

    srv = http.server.HTTPServer(("0.0.0.0", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    monkeypatch.setenv("PCREMOTE_HOME", str(tmp_path / "h"))
    (tmp_path / "h").mkdir()
    (tmp_path / "h" / "config.json").write_text(f'{{"port": {port}}}')
    opened = []
    monkeypatch.setattr(cli.tray, "open_page", lambda p, path="/desktop": opened.append((p, path)))
    try:
        assert cli.main([]) == 0
    finally:
        srv.shutdown()
        srv.server_close()
    assert "Couchpad is already running." in capsys.readouterr().out
    assert opened == [(port, "/desktop")]  # the second launch opens the window of the first
