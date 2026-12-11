import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote, urlparse

from . import admin

MAX_APPS = 500
DEFAULT_TIMEOUT, MAX_TIMEOUT = 30, 300


def url_ok(url) -> bool:
    """http(s) with a host and no whitespace/control characters (startfile would act on the raw string)."""
    if not isinstance(url, str) or any(ord(c) <= 0x20 or ord(c) == 0x7F for c in url):
        return False
    try:
        u = urlparse(url)
    except ValueError:
        return False
    return u.scheme in ("http", "https") and bool(u.netloc)


MAX_QUERY = 100


def spotify_uri(q=None) -> str:
    """`spotify:` (open) or `spotify:search:<q>`; ValueError for anything startfile should not be handed."""
    if q is None:
        return "spotify:"
    if not isinstance(q, str) or not q.strip() or len(q) > MAX_QUERY or any(ord(c) < 0x20 or ord(c) == 0x7F for c in q):
        raise ValueError("invalid query")
    return "spotify:search:" + quote(q.strip(), safe="")


class AppNotFound(Exception):
    pass


def _default_roots() -> list[Path]:
    sub = Path("Microsoft/Windows/Start Menu/Programs")
    return [Path(base) / sub for var in ("APPDATA", "PROGRAMDATA") if (base := os.environ.get(var))]


def _open(target) -> None:
    """The system's default handler for a URL or file."""
    if sys.platform == "win32":
        admin.open_target(target)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(target)])


STORE = "shell:AppsFolder\\"


def _store_apps() -> list[tuple[str, str]]:
    """(name, target) of Microsoft Store apps: they have no Start Menu shortcut."""
    script = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | Where-Object AppID -like '*!*' | ConvertTo-Json -Compress"
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                             timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True).stdout
        found = json.loads(out.decode("utf-8-sig") or "[]")
        return [(a["Name"], STORE + a["AppID"]) for a in (found if isinstance(found, list) else [found])]
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return []


class Launcher:
    def __init__(self, start_menu_roots: list[Path] | None = None, store_apps=None):
        # a launcher given its own folders (tests) lists only those
        self.store_apps = store_apps or (_store_apps if start_menu_roots is None and sys.platform == "win32" else list)
        self._store: tuple[float, list] | None = None
        self.roots = _default_roots() if start_menu_roots is None else [Path(r) for r in start_menu_roots]

    def open_url(self, url: str) -> None:
        if not url_ok(url):
            raise ValueError("invalid url")
        _open(url)

    def open_spotify(self, q=None) -> None:
        _open(spotify_uri(q))

    def _scan(self) -> dict[str, tuple[str, Path | str]]:
        found: dict[str, tuple[str, Path | str]] = {}
        if self._store is None or time.monotonic() - self._store[0] > 300:
            self._store = (time.monotonic(), self.store_apps())
        for name, target in self._store[1]:
            found[hashlib.sha256(target.encode()).hexdigest()[:12]] = (name, target)
        for root in self.roots:
            for p in root.rglob("*.lnk"):
                full = p.resolve()
                found[hashlib.sha256(str(full).encode()).hexdigest()[:12]] = (full.stem, full)
        return found

    def list_apps(self) -> list[dict]:
        apps = [{"id": i, "name": n} for i, (n, _) in self._scan().items()]
        return sorted(apps, key=lambda a: (a["name"].lower(), a["id"]))[:MAX_APPS]

    def open_app(self, app_id: str) -> None:
        hit = self._scan().get(app_id)
        if not hit:
            raise AppNotFound(app_id)
        try:
            admin.open_target(str(hit[1]))
        except OSError:  # shortcut deleted since the scan
            raise AppNotFound(app_id) from None

    def run(self, argv, script, cwd, timeout) -> tuple[int | None, str | None]:
        if script is not None:
            argv = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", script]
        timeout = min(timeout or DEFAULT_TIMEOUT, MAX_TIMEOUT)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        try:
            proc = admin.popen(argv, cwd=cwd, creationflags=flags, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, ValueError):
            return None, "cannot start"
        try:
            return proc.wait(timeout=timeout), None
        except subprocess.TimeoutExpired:
            _kill_tree(proc)
            return None, "timeout"


def _kill_tree(proc) -> None:
    if sys.platform == "win32":
        try:  # /T also kills children
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            pass
    proc.kill()
    proc.wait()
