"""System tray icon. pystray and Pillow are imported lazily so tests and headless runs never need them."""
import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path
from urllib.parse import urlencode

from . import admin, autostart
from .config import MARKS


def local_url(port: int, path: str = "/desktop") -> str:
    return f"http://127.0.0.1:{port}{path}"


def app_browser(env=os.environ, exists=os.path.isfile, which=shutil.which) -> str | None:
    """Edge or Chrome, for an app-like window (--app=<url>). None means: use the default browser."""
    if sys.platform == "win32":
        subs = (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe")
        cands = [str(Path(env[k]) / s) for s in subs for k in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA") if env.get(k)]
    elif sys.platform == "darwin":
        cands = ["/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                 "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    else:
        cands = []
    for c in cands:
        if exists(c):
            return c
    for name in ("msedge", "microsoft-edge", "google-chrome", "chrome", "chromium", "chromium-browser"):
        if p := which(name):
            return p
    return None


def login_path(path: str, key: str | None) -> str:
    """/desktop#phones -> /desktop/login?k=<launch key>&to=phones; the server swaps the key for a cookie."""
    if not key:
        return path  # no key file: the window explains how to open it
    to = path.partition("#")[2]
    return "/desktop/login?" + urlencode({"k": key, **({"to": to} if to else {})})


def open_page(port: int, path: str = "/desktop", opener=None, find=app_browser, popen=admin.popen,
              key=None, native: bool | None = None) -> bool:
    """Open the desktop window: our own window on Windows, else an app window (Edge/Chrome), else the default browser.
    PCREMOTE_NO_BROWSER=1 suppresses it (tests, smoke)."""
    if os.environ.get("PCREMOTE_NO_BROWSER"):
        return False
    if native if native is not None else sys.platform == "win32":
        run = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "pcremote"]
        try:
            popen([*run, "--port", str(port), "window", path])
            return True
        except OSError:
            pass
    from .desktop import read_key
    url = local_url(port, login_path(path, key or read_key()))
    exe = find()
    if exe:
        try:
            popen([exe, f"--app={url}", "--window-size=1200,820"])
            return True
        except OSError:
            pass
    if opener is None:
        opener = admin.open_target if admin.active() else webbrowser.open
        opener(url)
        return True
    return bool(opener(url))


def open_file(path: Path) -> None:
    if sys.platform == "win32":
        admin.open_target(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


def mark(theme: str, size: int = 64):
    """The logo (the shapes of web/icon.svg) in a theme's colours, drawn 4x and shrunk for smooth edges."""
    from PIL import Image, ImageDraw
    tile, pad, dot = MARKS[theme]
    img = Image.new("RGBA", (size * 4, size * 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    k = size * 4 / 512
    box = lambda *v: [x * k for x in v]
    d.rounded_rectangle(box(0, 0, 512, 512), 112 * k, fill=tile)
    d.rounded_rectangle(box(96, 140, 416, 372), 48 * k, fill=pad)
    d.ellipse(box(284, 204, 352, 272), fill=dot)
    return img.resize((size, size), Image.LANCZOS)


def start(port: int, theme: str, macros_path: Path, on_quit, opener=open_page):
    """Start the tray in its own thread; returns the icon (call .stop()), or None if pystray is unavailable."""
    try:
        import pystray
        image = mark(theme)
    except Exception as e:  # missing package or no tray (headless Linux)
        print(f"No tray icon ({type(e).__name__}); running without it.", flush=True)
        return None

    def toggle_autostart(icon, item):
        (autostart.disable if autostart.is_enabled() else autostart.enable)()

    menu = pystray.Menu(
        pystray.MenuItem("Open Couchpad", lambda i, it: opener(port, "/desktop"), default=True),
        pystray.MenuItem("Show pairing QR", lambda i, it: opener(port, "/desktop#connect")),
        pystray.MenuItem("Paired phones", lambda i, it: opener(port, "/desktop#phones")),
        pystray.MenuItem("Start with computer", toggle_autostart, checked=lambda it: autostart.is_enabled()),
        pystray.MenuItem("Open macros.json", lambda i, it: open_file(macros_path)),
        pystray.MenuItem("Quit", lambda i, it: on_quit()),
    )
    icon = pystray.Icon("couchpad", image, "Couchpad", menu)
    icon.run_detached()
    return icon
