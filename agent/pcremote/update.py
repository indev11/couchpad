"""Updates from this project's GitHub Releases.

Nothing is contacted unless "Check for updates" is pressed or the "Update automatically" setting is on.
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

from . import __version__

REPO = "indev11/couchpad"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
DOWNLOADS = f"https://github.com/{REPO}/releases/download/"
SETUP = "Couchpad-Setup.exe"
# !firewall: the rule from the first install still applies, and re-adding it would raise an administrator prompt.
FLAGS = ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/FORCECLOSEAPPLICATIONS", "/MERGETASKS=!firewall",
         "/relaunch=1"]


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
    path = Path(tempfile.mkdtemp(prefix="couchpad-update-")) / SETUP
    path.write_bytes(data)
    return path


def install(path: Path) -> None:
    """Start the installer on its own; it closes Couchpad, replaces it and starts it again."""
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetDllDirectoryW(None)  # PyInstaller's DLL folder must not leak into the installer
    subprocess.Popen([str(path), *FLAGS], close_fds=True,
                     env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"},  # the relaunched app is its own instance
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


async def watch(cfg, busy, *, first: float = 60, tick: float = 600, day: float = 86400, allowed=can_install,
                find=check, get=download, run_installer=install) -> None:
    """While "Update automatically" is on: look once a day, install when no phone is connected."""
    looked = None
    await asyncio.sleep(first)
    while True:
        if cfg.auto_update and allowed() and not busy() and (looked is None or time.monotonic() - looked >= day):
            looked = time.monotonic()
            loop = asyncio.get_running_loop()
            try:
                release = await loop.run_in_executor(None, find)
                if release:
                    path = await loop.run_in_executor(None, get, release)
                    if busy():
                        looked = None  # a phone arrived during the download: try again later
                    else:
                        run_installer(path)
            except Exception as e:  # offline, rate-limited, bad release: try again tomorrow
                print(f"Update check failed: {type(e).__name__}: {e}", flush=True)
        await asyncio.sleep(tick)
