import socket

import pytest

from pcremote import __main__ as cli
from pcremote import config
from pcremote.auth import DeviceStore


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "fresh" / "pcremote"  # does not exist yet
    monkeypatch.setenv("PCREMOTE_HOME", str(h))
    return h


def test_devices_list_and_revoke(home, capsys):
    store = DeviceStore(config.appdata_dir() / "devices.json")
    store.add("Alice iPhone")
    store.add("Bob iPhone")
    assert cli.main(["devices", "list"]) == 0
    out = capsys.readouterr().out
    assert "Alice iPhone" in out and "Bob iPhone" in out
    dev = store.list()[0]
    assert cli.main(["devices", "revoke", dev.id]) == 0
    assert f"Revoked {dev.name}." in capsys.readouterr().out
    assert [d.name for d in store.list()] == ["Bob iPhone"]
    assert cli.main(["devices", "revoke", "nope"]) == 1
    assert "No such device." in capsys.readouterr().out


def test_devices_list_empty_on_fresh_home(home, capsys):
    assert not home.exists()
    assert cli.main(["devices", "list"]) == 0
    assert "No devices paired." in capsys.readouterr().out
    assert home.exists()


def test_autostart_cli(monkeypatch, capsys):
    from pcremote import autostart
    calls = []
    monkeypatch.setattr(autostart, "enable", lambda: calls.append("on"))
    monkeypatch.setattr(autostart, "disable", lambda: calls.append("off"))
    monkeypatch.setattr(autostart, "is_enabled", lambda: True)
    assert cli.main(["autostart", "on"]) == 0
    assert cli.main(["autostart", "off"]) == 0
    assert cli.main(["autostart", "status"]) == 0
    assert calls == ["on", "off"]
    assert "on" in capsys.readouterr().out


def test_serve_port_in_use_prints_clear_message_and_exits_1(home, capsys):
    s = socket.socket()
    s.bind(("0.0.0.0", 0))
    s.listen()
    port = s.getsockname()[1]
    home.mkdir(parents=True)
    (home / "config.json").write_text(f'{{"port": {port}}}')
    try:
        assert cli.main([]) == 1
    finally:
        s.close()
    err = capsys.readouterr().err
    assert err.strip() == f'Port {port} is in use. Change "port" in {home / "config.json"} or close the other program.'
    assert "Traceback" not in err


async def test_pin_watcher_reprints_on_rotation():
    class P:
        pin = "111111"

    out = []
    p = P()
    import asyncio
    t = asyncio.create_task(cli.watch_pin(p, out.append, interval=0.01))
    await asyncio.sleep(0.05)
    p.pin = "222222"
    await asyncio.sleep(0.05)
    t.cancel()
    assert out == ["Pairing PIN: 222222"]


def test_pairing_event_messages():
    out = []
    cb = cli.pairing_event_printer(out.append)
    cb("locked"); cb("disabled")
    assert out == ["Pairing locked for 60 s after 5 wrong PINs.",
                   "Pairing disabled after repeated wrong PINs; press New PIN in the Couchpad window."]


def test_tray_and_port_flags(monkeypatch):
    seen = []
    monkeypatch.setattr(cli, "serve", lambda port=None, use_tray=False, background=False: seen.append((port, use_tray)) or 0)
    cli.main([])
    cli.main(["--port", "9100", "--tray"])
    cli.main(["--tray", "--no-tray"])
    assert seen == [(None, False), (9100, True), (None, False)]


def test_open_page_respects_no_browser_env(monkeypatch):
    from pcremote import tray
    calls = []
    assert tray.open_page(8765, opener=calls.append, popen=calls.append) is False and calls == []  # conftest sets the env
    monkeypatch.delenv("PCREMOTE_NO_BROWSER")
    tray.open_page(8765, "/desktop#phones", opener=lambda u: calls.append(u) or True, find=lambda: None, native=False)
    assert calls == ["http://127.0.0.1:8765/desktop#phones"]


def test_open_page_uses_app_window_when_edge_or_chrome_found(monkeypatch):
    from pcremote import tray
    monkeypatch.delenv("PCREMOTE_NO_BROWSER")
    launched, opened = [], []
    assert tray.open_page(8765, opener=opened.append, find=lambda: "C:/Edge/msedge.exe", popen=launched.append, native=False)
    assert launched == [["C:/Edge/msedge.exe", "--app=http://127.0.0.1:8765/desktop", "--window-size=1200,820"]]
    assert opened == []

    def broken(cmd):
        raise OSError("gone")
    tray.open_page(8765, opener=lambda u: opened.append(u) or True, find=lambda: "C:/x.exe", popen=broken, native=False)
    assert opened == ["http://127.0.0.1:8765/desktop"]  # falls back to the default browser


def test_app_browser_prefers_edge_then_chrome_then_path(monkeypatch):
    from pcremote import tray
    monkeypatch.setattr(tray.sys, "platform", "win32")
    env = {"PROGRAMFILES(X86)": "C:/PF86", "PROGRAMFILES": "C:/PF", "LOCALAPPDATA": "C:/LA"}
    edge = str(tray.Path("C:/PF86") / r"Microsoft\Edge\Application\msedge.exe")
    chrome = str(tray.Path("C:/LA") / r"Google\Chrome\Application\chrome.exe")
    no_which = lambda n: None
    assert tray.app_browser(env, exists=lambda p: p in (edge, chrome), which=no_which) == edge
    assert tray.app_browser(env, exists=lambda p: p == chrome, which=no_which) == chrome
    assert tray.app_browser(env, exists=lambda p: False, which=lambda n: "/bin/chromium" if n == "chromium" else None) == "/bin/chromium"
    assert tray.app_browser(env, exists=lambda p: False, which=no_which) is None


def test_tray_menu_opens_the_window_by_default(monkeypatch, tmp_path):
    import types
    from pcremote import tray
    items = []

    class Item:
        def __init__(self, text, action, default=False, checked=None):
            self.text, self.action, self.default = text, action, default
            items.append(self)

    class Icon:
        def __init__(self, *a): pass
        def run_detached(self): pass

    monkeypatch.setitem(__import__("sys").modules, "pystray", types.SimpleNamespace(Menu=lambda *a: a, MenuItem=Item, Icon=Icon))
    monkeypatch.setattr(tray, "mark", lambda theme, size=64: None)
    opened = []
    assert tray.start(8765, "amber", tmp_path / "m.json", lambda: None, opener=lambda p, path: opened.append(path))
    assert [i.text for i in items][:3] == ["Open Couchpad", "Show pairing QR", "Paired phones"]
    assert [i.text for i in items if i.default] == ["Open Couchpad"]
    for i in items[:3]:
        i.action(None, None)
    assert opened == ["/desktop", "/desktop#connect", "/desktop#phones"]


def test_desktop_command_opens_running_instance(monkeypatch, capsys):
    from pcremote import tray
    seen = []
    monkeypatch.setattr(cli, "is_couchpad", lambda port: port == 9100)
    monkeypatch.setattr(tray, "open_page", lambda port, path="/desktop": seen.append((port, path)))
    assert cli.main(["--port", "9100", "desktop"]) == 0
    assert seen == [(9100, "/desktop")] and "http://127.0.0.1:9100/desktop" in capsys.readouterr().out
    assert cli.main(["--port", "9200", "desktop"]) == 1
    assert "not running" in capsys.readouterr().out and len(seen) == 1


def test_open_page_logs_in_with_the_launch_key(monkeypatch):
    from pcremote import config, tray
    monkeypatch.delenv("PCREMOTE_NO_BROWSER")
    (config.appdata_dir() / "desktop.key").write_text("KEY123")
    seen = []
    tray.open_page(8765, "/desktop#phones", opener=seen.append, find=lambda: None, native=False)
    tray.open_page(8765, opener=seen.append, find=lambda: None, native=False)
    assert seen == ["http://127.0.0.1:8765/desktop/login?k=KEY123&to=phones", "http://127.0.0.1:8765/desktop/login?k=KEY123"]
    assert tray.login_path("/desktop#connect", None) == "/desktop#connect"  # no key file: plain page explains


def test_second_launch_keeps_the_running_instances_key(home, monkeypatch):
    from pcremote import tray
    s = socket.socket()
    s.bind(("0.0.0.0", 0))
    s.listen()
    home.mkdir(parents=True)
    (home / "config.json").write_text(f'{{"port": {s.getsockname()[1]}}}')
    (home / "desktop.key").write_text("RUNNING")
    opened = []
    monkeypatch.setattr(cli, "is_couchpad", lambda port: True)
    monkeypatch.setattr(cli, "key_works", lambda port: True)
    monkeypatch.setattr(tray, "open_page", lambda port, path="/desktop": opened.append(port))
    try:
        assert cli.main([]) == 0
    finally:
        s.close()
    assert opened and (home / "desktop.key").read_text() == "RUNNING"


@pytest.mark.parametrize("frozen,first,background,want", [
    (True, False, False, True), (True, False, True, False), (True, True, True, True),
    (False, False, False, False), (False, True, False, True)])
def test_window_opens_on_manual_launch(frozen, first, background, want):
    assert cli.opens_window(frozen, first, background) is want


def test_another_accounts_instance_is_reported_not_opened(home, monkeypatch, capsys):
    s = socket.socket()
    s.bind(("0.0.0.0", 0))
    s.listen()
    home.mkdir(parents=True)
    (home / "config.json").write_text(f'{{"port": {s.getsockname()[1]}}}')
    monkeypatch.setattr(cli, "is_couchpad", lambda port: True)
    monkeypatch.setattr(cli, "key_works", lambda port: False)
    try:
        assert cli.main([]) == 1
    finally:
        s.close()
    assert "another account" in capsys.readouterr().err


async def test_key_works_only_with_the_running_instances_key(home, aiohttp_server):
    import asyncio
    from aiohttp import web
    from pcremote import desktop
    from pcremote.auth import PairingState
    app = web.Application()
    desktop.add_routes(app, config.Config(), DeviceStore(config.appdata_dir() / "d.json"), PairingState())
    server = await aiohttp_server(app)
    run = asyncio.get_running_loop().run_in_executor
    assert await run(None, cli.key_works, server.port) is False  # no key file: someone else's instance
    app[desktop.PUBLISH_KEY]()
    assert await run(None, cli.key_works, server.port) is True


def test_open_page_starts_our_own_window_without_the_key_on_the_command_line(monkeypatch):
    from pcremote import tray
    monkeypatch.delenv("PCREMOTE_NO_BROWSER")
    launched = []
    assert tray.open_page(9100, "/desktop#phones", popen=launched.append, native=True)
    assert launched[0][1:] == ["-m", "pcremote", "--port", "9100", "window", "/desktop#phones"]


def test_window_falls_back_to_the_browser_when_it_cannot_run(monkeypatch):
    from pcremote import __main__ as cli

    def no_webview2(url, theme):
        raise RuntimeError("WebView2 is not installed")
    seen = []
    monkeypatch.setattr(cli.window, "show", no_webview2)
    monkeypatch.setattr(cli.tray, "open_page", lambda port, path, native: seen.append((port, path, native)))
    assert cli.main(["--port", "9100", "window", "/desktop#connect"]) == 0
    assert seen == [(9100, "/desktop#connect", False)]


def test_title_bar_buttons_post_window_commands():
    from pcremote import window
    sent = []
    bridge = window.Bridge(None, lambda: 7, post=lambda hwnd, msg, wp, lp: sent.append((hwnd.value, msg, wp)),
                           zoomed=lambda hwnd: 1)
    for name in ("minimize", "maximize", "restore", "close", "anything else"):
        bridge.command(name)
    assert sent == [(7, 0x0112, 0xF020), (7, 0x0112, 0xF030), (7, 0x0112, 0xF120), (7, 0x0112, 0xF060)]
    assert bridge.maximized() is True
    assert bridge.framed() is False


def test_title_bar_takes_the_theme_colours():
    from pcremote import window
    assert window.colorref("#1a1918") == 0x18191A
    got = {}
    window.paint_title_bar(1, "amber", lambda hwnd, attr, value, size: got.__setitem__(attr, value._obj.value))
    assert got[35] == got[34] == 0x18191A and got[20] == 1
    window.paint_title_bar(1, "linen", lambda hwnd, attr, value, size: got.__setitem__(attr, value._obj.value))
    assert got[20] == 0  # light theme: dark buttons on a light bar
    painted = []
    window.Bridge(painted.append).theme("rose")
    window.Bridge(painted.append).theme("../nope")
    assert painted == ["rose"]


def test_every_theme_matches_the_stylesheet_and_stays_readable():
    import re
    from pathlib import Path
    from pcremote.config import MARKS, THEMES
    from pcremote import tray
    css = (Path(__file__).resolve().parents[2] / "web" / "style.css").read_text(encoding="utf-8")
    base = dict(re.findall(r"(--[\w-]+): (#[0-9a-f]{6});", css.split('[data-theme="amber"] {')[1].split("}")[0]))

    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]
        return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]

    def ratio(a, b):
        hi, lo = sorted((lum(a), lum(b)), reverse=True)
        return (hi + .05) / (lo + .05)

    for name, (bg, text) in THEMES.items():
        block = css.split(f'[data-theme="{name}"] {{')[1].split("}")[0]
        v = base | dict(re.findall(r"(--[\w-]+): (#[0-9a-f]{6});", block))
        assert (v["--bg"], v["--text"]) == (bg, text), name
        tile, pad = (v["--k1"], v["--slab"]) if name == "linen" else (v["--slab"], v["--k1"])
        assert MARKS[name] == (tile, pad, v["--accent"]), name
        logo = tray.mark(name, 128)
        assert logo.size == (128, 128) and logo.getpixel((80, 60))[:3] == tuple(bytes.fromhex(v["--accent"][1:])), name
        for fg, back in (("--text", "--k1"), ("--muted", "--k1"), ("--muted", "--slab"), ("--accent", "--bg"),
                         ("--accent", "--k2"), ("--on-accent", "--accent"), ("--on-accent", "--a1"), ("--bad", "--slab")):
            assert ratio(v[fg], v[back]) >= 4.5, (name, fg, back, round(ratio(v[fg], v[back]), 2))
