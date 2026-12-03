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
                   "Pairing disabled after repeated wrong PINs; restart PC Remote."]


def test_tray_and_port_flags(monkeypatch):
    seen = []
    monkeypatch.setattr(cli, "serve", lambda port=None, use_tray=False: seen.append((port, use_tray)) or 0)
    cli.main([])
    cli.main(["--port", "9100", "--tray"])
    cli.main(["--tray", "--no-tray"])
    assert seen == [(None, False), (9100, True), (None, False)]


def test_open_page_respects_no_browser_env(monkeypatch):
    from pcremote import tray
    calls = []
    assert tray.open_page(8765, opener=calls.append) is False and calls == []  # conftest sets the env
    monkeypatch.delenv("PCREMOTE_NO_BROWSER")
    tray.open_page(8765, "/devices", opener=lambda u: calls.append(u) or True)
    assert calls == ["http://127.0.0.1:8765/devices"]
