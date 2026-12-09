import asyncio
import sys
from pathlib import Path

import pytest

from pcremote import admin, launcher, update
from pcremote.__main__ import hand_over
from pcremote.runner import MacroRunner


def test_not_active_outside_the_installed_admin_copy():
    assert admin.active() is False  # even in an elevated CI shell: there is no marker next to a frozen exe


def test_scrub_drops_variables_that_load_code(tmp_path):
    env = {"COR_PROFILER_PATH": "x.dll", "CoreClr_Profiler": "y", "DOTNET_STARTUP_HOOKS": "z", "windir": "C:\\evil",
           "PATH": "C:\\Users\\me\\bin", "PSModulePath": "C:\\Users\\me\\Modules", "TEMP": "t", "HOME": "keep"}
    admin.scrub(env, root="C:\\Windows", temp=tmp_path / "tmp")
    assert not [k for k in env if k.upper().startswith(("COR", "DOTNET"))]
    assert env["windir"] == env["SystemRoot"] == "C:\\Windows" and env["HOME"] == "keep"
    assert "me" not in env["PATH"] + env["PSModulePath"]
    assert env["TEMP"] == env["TMP"] == str(tmp_path / "tmp")


def test_own_addresses_are_recognised():
    assert admin.is_this_computer("127.0.0.1") and admin.is_this_computer("::ffff:127.0.0.1")
    assert not admin.is_this_computer("192.0.2.7")  # documentation range: never ours



def test_everything_opened_in_admin_mode_goes_through_the_unelevated_start(monkeypatch):
    started = []
    monkeypatch.setattr(admin, "active", lambda: True)
    monkeypatch.setattr(admin, "Popen", lambda argv, **kw: started.append(argv))
    admin.open_target("https://example.com")
    admin.popen(["notepad"])
    assert started == [[sys.executable, "shell-open", "https://example.com"], ["notepad"]]


def test_macro_commands_use_the_unelevated_start(monkeypatch):
    class Done:
        pid = 1
        wait = staticmethod(lambda timeout=None: 0)

    started = []
    monkeypatch.setattr(admin, "active", lambda: True)
    monkeypatch.setattr(admin, "Popen", lambda argv, **kw: started.append(argv) or Done())
    assert launcher.Launcher([]).run(["cmd", "/c", "exit"], None, None, None) == (0, None)
    assert started == [["cmd", "/c", "exit"]]


class Keys:
    def __init__(self):
        self.sent = []

    def key(self, k, mods):
        self.sent.append(k)

    def text(self, s):
        self.sent.append(s)


@pytest.mark.parametrize("steps,sent", [
    ([{"key": "f4", "mods": ["alt"]}], ["f4"]),  # one key press: allowed
    ([{"key": "a"}, {"key": "b"}], []),  # a sequence: not into an administrator window
    ([{"text": "cmd"}], []),
])
def test_macros_do_not_type_into_administrator_windows(steps, sent):
    keys = Keys()
    result = asyncio.run(MacroRunner(keys, None, admin_front=lambda: True).run({"id": "x", "steps": steps}))
    assert keys.sent == sent and result.ok == bool(sent)


def test_task_runs_elevated_at_normal_priority():
    script = admin.task_script(Path("C:/Program Files/Couchpad Admin/Couchpad.exe"))
    assert "-RunLevel Highest" in script and "-Priority 4" in script and "--background" in script


def test_ordinary_start_hands_over_to_the_admin_copy(monkeypatch):
    monkeypatch.setattr(admin, "elevated", lambda: False)
    monkeypatch.setattr(admin, "installed", lambda: True)
    monkeypatch.setattr(admin, "start_task", lambda: True)
    assert hand_over(background=True) is True
    monkeypatch.setattr(admin, "start_task", lambda: False)  # another account's task: carry on as usual
    assert hand_over(background=True) is False


def test_admin_update_keeps_admin_mode_and_asks_for_the_window(monkeypatch, tmp_path):
    ran = []
    monkeypatch.setattr(admin, "active", lambda: True)
    monkeypatch.setattr(admin, "here", lambda: tmp_path)
    monkeypatch.setattr(update.subprocess, "Popen", lambda argv, **kw: ran.append(argv))
    monkeypatch.setattr(update.sys, "platform", "linux")
    update.install(tmp_path / update.SETUP, window=True)
    assert "/MERGETASKS=adminmode,!firewall" in ran[0]
    assert update.take_window_request() is True and update.take_window_request() is False


def test_admin_mode_refuses_phones_on_this_computer(tmp_path):
    from aiohttp import WSServerHandshakeError
    from aiohttp.test_utils import TestClient, TestServer

    from pcremote.auth import DeviceStore, PairingState
    from pcremote.config import Config
    from pcremote.server import make_app

    async def go():
        app = make_app(Config(), None, DeviceStore(tmp_path / "d.json"), PairingState(), tmp_path,
                       refuse_local=True)
        async with TestClient(TestServer(app)) as client:
            with pytest.raises(WSServerHandshakeError) as e:
                await client.ws_connect("/ws")
            assert e.value.status == 403

    asyncio.run(go())
