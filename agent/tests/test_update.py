import asyncio
import hashlib
import json

import pytest

from pcremote import update
from pcremote.config import Config

SETUP_URL = update.DOWNLOADS + "v9.0.0/Couchpad-Setup.exe"
SUMS_URL = update.DOWNLOADS + "v9.0.0/SHA256SUMS.txt"


def release(tag="v9.0.0", setup=SETUP_URL):
    return json.dumps({"tag_name": tag, "assets": [{"name": "Couchpad-Setup.exe", "browser_download_url": setup},
                                                   {"name": "SHA256SUMS.txt", "browser_download_url": SUMS_URL}]}).encode()


def test_only_a_newer_release_counts():
    assert update.check("0.3.0", lambda url: release())["version"] == "9.0.0"
    assert update.check("9.0.0", lambda url: release()) is None
    assert update.check("10.0.0", lambda url: release()) is None


def test_files_outside_the_release_page_are_refused():
    with pytest.raises(ValueError):
        update.check("0.3.0", lambda url: release(setup="https://example.com/Couchpad-Setup.exe"))


def test_download_must_match_its_checksum():
    rel = {"setup": SETUP_URL, "sums": SUMS_URL}
    good = f"{hashlib.sha256(b'new').hexdigest()}  Couchpad-Setup.exe\r\n".encode()
    path = update.download(rel, {SETUP_URL: b"new", SUMS_URL: good}.__getitem__)
    assert path.read_bytes() == b"new"
    path.unlink()
    for files in ({SETUP_URL: b"tampered", SUMS_URL: good}, {SETUP_URL: b"new", SUMS_URL: b""}):
        with pytest.raises(ValueError):
            update.download(rel, files.__getitem__)


@pytest.mark.parametrize("on, busy, expected", [(True, False, ["setup"]), (False, False, []), (True, True, [])])
async def test_auto_update_waits_for_the_setting_and_an_idle_pc(on, busy, expected):
    ran = []
    task = asyncio.create_task(update.watch(
        Config(auto_update=on, update_check=False), lambda: busy, {}, first=0, tick=0.001, allowed=lambda: True,
        find=lambda: {"version": "9.0.0"}, get=lambda rel: "setup", run_installer=ran.append))
    await asyncio.sleep(0.2)
    task.cancel()
    assert ran == expected  # once, not once per tick


@pytest.mark.parametrize("check, expected", [(True, ["Couchpad 9.0.0 is available. Open Couchpad to update."]), (False, [])])
async def test_a_new_version_is_announced_once_and_not_installed_by_itself(check, expected):
    said, ran, found = [], [], {}
    task = asyncio.create_task(update.watch(
        Config(update_check=check), lambda: False, found, said.append, first=0, tick=0.001, day=0.01,
        allowed=lambda: True, find=lambda: {"version": "9.0.0"}, get=lambda rel: "setup", run_installer=ran.append))
    await asyncio.sleep(0.2)
    task.cancel()
    assert said == expected and ran == [] and found.get("latest") == ("9.0.0" if check else None)


@pytest.mark.parametrize("window, flag", [(True, "/relaunch=window"), (False, "/relaunch=1")])
def test_the_installer_runs_unseen_and_is_told_how_to_come_back(monkeypatch, tmp_path, window, flag):
    ran = []
    monkeypatch.setattr(update.subprocess, "Popen", lambda argv, **k: ran.append(argv))
    update.install(tmp_path / "setup.exe", window)
    assert "/VERYSILENT" in ran[0] and ran[0][-1] == flag
