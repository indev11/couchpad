"""Updates from this project's GitHub Releases.

GitHub is contacted when "Check for updates" is pressed, and once a day while "Tell me about new versions" (on by
default) or "Update automatically" (off by default) is on.
The installer must match the SHA256SUMS.txt of the same release. That catches a broken download; it does not
protect against someone who can publish releases of this repository (the installer is not code-signed).
"""
import asyncio
import ctypes
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from . import __version__, admin

REPO = "indev11/couchpad"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
DOWNLOADS = f"https://github.com/{REPO}/releases/download/"
SETUP = "Couchpad-Setup.exe"
WINDOW_REQUEST = ".open-window"
# !firewall: the rule from the first install still applies, and re-adding it would raise an administrator prompt.
# /VERYSILENT: no installer window at all; Couchpad shows its own "Updating" message.
FLAGS = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/FORCECLOSEAPPLICATIONS", "/MERGETASKS=!firewall"]


def can_install() -> bool:
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Couchpad"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def _parts(version: str) -> tuple:
    return tuple(int(p) for p in version.split("."))


def check(current: str = __version__, get=fetch) -> dict | None:
    """The newer release, or None. Raises OSError/ValueError/KeyError when GitHub cannot be read."""
    release = json.loads(get(API))
    version = release["tag_name"].lstrip("v")
    if _parts(version) <= _parts(current):
        return None
    urls = {a["name"]: a["browser_download_url"] for a in release["assets"]}
    found = {"version": version, "setup": urls[SETUP], "sums": urls["SHA256SUMS.txt"]}
    if not all(found[k].startswith(DOWNLOADS) for k in ("setup", "sums")):
        raise ValueError("release files are not on this project's release page")
    return found


def download(release: dict, get=fetch) -> Path:
    lines = (line.split() for line in get(release["sums"]).decode("utf-8-sig").splitlines())
    want = next((parts[0] for parts in lines if parts[1:] == [SETUP]), None)
    data = get(release["setup"])
    if want is None or hashlib.sha256(data).hexdigest() != want.lower():
        raise ValueError("the download does not match its checksum")
    # admin mode runs this installer with its rights: keep it where no other program can swap it
    folder = admin.here() / "update" if admin.active() else None
    if folder:
        folder.mkdir(exist_ok=True)
    path = Path(tempfile.mkdtemp(prefix="couchpad-update-", dir=folder)) / SETUP
    path.write_bytes(data)
    return path


def install(path: Path, window: bool = False) -> None:
    """Start the installer on its own; it closes Couchpad, replaces it and starts it again, with its window if asked."""
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetDllDirectoryW(None)  # PyInstaller's DLL folder must not leak into the installer
    flags = FLAGS
    if admin.active():
        flags = [f.replace("=!firewall", "=adminmode,!firewall") for f in FLAGS]
        if window:
            (admin.here() / WINDOW_REQUEST).write_text("1", encoding="utf-8")
    subprocess.Popen([str(path), *flags, f"/relaunch={'window' if window else 1}"], close_fds=True,
                     env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"},  # the relaunched app is its own instance
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


def take_window_request() -> bool:
    flag = admin.here() / WINDOW_REQUEST
    asked = flag.exists()
    flag.unlink(missing_ok=True)
    return asked


async def watch(cfg, busy, found: dict, notify=lambda message: None, *, first: float = 60, tick: float = 600,
                day: float = 86400, allowed=can_install, find=check, get=download, run_installer=install) -> None:
    """Look once a day. Say when there is a newer version; with "Update automatically", install it while no phone is
    connected. found["latest"] is what the window shows."""
    looked = release = told = None
    await asyncio.sleep(first)
    while True:
        if cfg.update_check or cfg.auto_update:
            loop = asyncio.get_running_loop()
            try:
                if looked is None or time.monotonic() - looked >= day:
                    looked = time.monotonic()
                    release = await loop.run_in_executor(None, find)
                    found["latest"] = release["version"] if release else None
                if release and cfg.auto_update and allowed():
                    if not busy():
                        path = await loop.run_in_executor(None, get, release)
                        if not busy():  # a phone may have arrived during the download: try again later
                            notify(f"Updating to {release['version']}. Couchpad restarts by itself.")
                            run_installer(path)
                            release = None
                elif release and release["version"] != told:
                    told = release["version"]
                    notify(f"Couchpad {told} is available. Open Couchpad to update.")
            except Exception as e:  # offline, rate-limited, bad release: try again tomorrow
                release = None
                print(f"Update check failed: {type(e).__name__}: {e}", flush=True)
        await asyncio.sleep(tick)
