"""System tray icon. pystray and Pillow are imported lazily so tests and headless runs never need them."""
import os
import subprocess
import sys
import webbrowser
from pathlib import Path

from . import autostart


def local_url(port: int, path: str = "/firstrun") -> str:
    return f"http://127.0.0.1:{port}{path}"


def open_page(port: int, path: str = "/firstrun", opener=webbrowser.open) -> bool:
    """Open a loopback page in the default browser. PCREMOTE_NO_BROWSER=1 suppresses it (tests, smoke)."""
    if os.environ.get("PCREMOTE_NO_BROWSER"):
        return False
    return bool(opener(local_url(port, path)))


def open_file(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


def _image(web_dir: Path):
    from PIL import Image, ImageDraw
    try:
        return Image.open(web_dir / "icon-192.png").convert("RGBA").resize((64, 64))
    except OSError:  # missing asset: a plain accent square still shows up in the tray
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        ImageDraw.Draw(img).rounded_rectangle((4, 4, 60, 60), 14, fill="#5eaaf7")
        return img


def start(port: int, web_dir: Path, macros_path: Path, on_quit, opener=open_page):
    """Start the tray in its own thread; returns the icon (call .stop()), or None if pystray is unavailable."""
    try:
        import pystray
        image = _image(web_dir)
    except Exception as e:  # missing package or no tray (headless Linux)
        print(f"No tray icon ({type(e).__name__}); running without it.", flush=True)
        return None

    def toggle_autostart(icon, item):
        (autostart.disable if autostart.is_enabled() else autostart.enable)()

    menu = pystray.Menu(
        pystray.MenuItem("Show pairing QR", lambda i, it: opener(port, "/firstrun"), default=True),
        pystray.MenuItem("Paired devices", lambda i, it: opener(port, "/devices")),
        pystray.MenuItem("Start with computer", toggle_autostart, checked=lambda it: autostart.is_enabled()),
        pystray.MenuItem("Open macros.json", lambda i, it: open_file(macros_path)),
        pystray.MenuItem("Quit", lambda i, it: on_quit()),
    )
    icon = pystray.Icon("couchpad", image, "Couchpad", menu)
    icon.run_detached()
    return icon
