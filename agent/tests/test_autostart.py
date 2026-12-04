import shutil
import sys

import pytest

from pcremote import autostart


def test_disable_and_status_when_absent(tmp_path):
    assert autostart.is_enabled(tmp_path) is False
    autostart.disable(tmp_path)  # no error
    (tmp_path / autostart.LNK_NAME).write_bytes(b"x")
    assert autostart.is_enabled(tmp_path) is True
    autostart.disable(tmp_path)
    assert autostart.is_enabled(tmp_path) is False


def test_enable_runs_powershell_minimized_with_python_and_agent_dir(tmp_path):
    seen = {}

    def run(cmd, **kw):
        seen["cmd"] = cmd

    autostart.enable(tmp_path, run=run)
    script = seen["cmd"][-1]
    assert "pythonw" not in script.lower() and "-m pcremote" in script
    assert "WindowStyle = 7" in script
    assert sys.executable in script
    assert str(tmp_path / autostart.LNK_NAME) in script
    assert "WorkingDirectory" in script


@pytest.mark.skipif(not shutil.which("powershell") or sys.platform != "win32", reason="needs powershell")
def test_enable_creates_real_lnk_in_temp_dir(tmp_path):
    autostart.enable(tmp_path)
    assert autostart.is_enabled(tmp_path)


def test_launchagent_plist_text():
    t = autostart.launchagent_plist(["/Applications/Couchpad.app/Contents/MacOS/Couchpad", "--x&y"])
    assert "<key>Label</key>" in t and "<string>app.couchpad</string>" in t
    assert "<key>RunAtLoad</key>\n  <true/>" in t
    assert "<string>/Applications/Couchpad.app/Contents/MacOS/Couchpad</string>" in t
    assert "--x&amp;y" in t  # xml-escaped


def test_desktop_entry_text_quotes_spaces():
    t = autostart.desktop_entry(["/home/me/My Apps/couchpad", "--tray"])
    assert t.startswith("[Desktop Entry]\n") and "Type=Application" in t
    assert 'Exec="/home/me/My Apps/couchpad" --tray\n' in t
    assert "Name=Couchpad" in t


def test_frozen_launch_command_starts_quietly(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert autostart.launch_command() == [sys.executable, "--background"]
