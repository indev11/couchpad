"""Deck mode: the picture on each key and what the PC knows about its state.

Pictures are made here and sent to the phone as images; a command's text never leaves the PC.
"""
import base64
import ctypes
import functools
import hashlib
import io
import logging
import os
import re
import sys
from ctypes import POINTER, byref, c_void_p, wintypes
from pathlib import Path

log = logging.getLogger("pcremote")
SIZE = 96
MAX_UPLOAD, MAX_IMAGES = 60 * 1024, 300  # a noisy 96px photo is about 50 KB as base64
_IMG_ID = re.compile(r"[0-9a-f]{16}")
_ICON_FILES = (".exe", ".lnk", ".url", ".appref-ms")


def _png(image) -> bytes:
    out = io.BytesIO()
    image.save(out, "PNG", optimize=True)
    return out.getvalue()


# ---------- icons from Windows ----------
def _shell_icon(path: str) -> bytes | None:
    """The icon Explorer shows for a file, as PNG (IShellItemImageFactory)."""
    from PIL import Image

    from .mixer import GUID, _call, _release

    class SIZE_(ctypes.Structure):
        _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]

    class BITMAP(ctypes.Structure):
        _fields_ = [("type", wintypes.LONG), ("width", wintypes.LONG), ("height", wintypes.LONG),
                    ("stride", wintypes.LONG), ("planes", wintypes.WORD), ("bpp", wintypes.WORD), ("bits", c_void_p)]

    ctypes.WinDLL("ole32").CoInitializeEx(None, 0)
    factory = c_void_p()
    iid = GUID("BCC18B79-BA16-442F-80C4-8A59C30C463B")
    create = ctypes.OleDLL("shell32").SHCreateItemFromParsingName
    create.argtypes = [wintypes.LPCWSTR, c_void_p, c_void_p, POINTER(c_void_p)]
    create(path, None, byref(iid), byref(factory))
    gdi = ctypes.WinDLL("gdi32")
    gdi.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, c_void_p]
    gdi.DeleteObject.argtypes = [wintypes.HANDLE]
    bitmap = wintypes.HANDLE()
    try:  # SIIGBF_ICONONLY: never a thumbnail of a document's content
        _call(factory, 3, SIZE_(SIZE, SIZE), 0x4, byref(bitmap), types=(SIZE_, ctypes.c_int, POINTER(wintypes.HANDLE)))
    finally:
        _release(factory)
    try:
        bm = BITMAP()
        if not gdi.GetObjectW(bitmap, ctypes.sizeof(bm), byref(bm)) or bm.bpp != 32 or not bm.bits:
            return None
        raw = ctypes.string_at(bm.bits, bm.width * abs(bm.height) * 4)
        image = Image.frombuffer("RGBA", (bm.width, abs(bm.height)), raw, "raw", "BGRA", 0, 1)
        if bm.height > 0:  # stored bottom-up
            image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        if image.getextrema()[3][1] == 0:  # old icons without an alpha channel
            image.putalpha(255)
        return _png(image)
    finally:
        gdi.DeleteObject(bitmap)


@functools.lru_cache(maxsize=256)
def _cached_icon(path: str, mtime: int) -> str | None:
    try:
        png = _shell_icon(path)
    except Exception:  # no icon, unreadable file
        log.debug("no icon for a deck key", exc_info=True)
        return None
    return "data:image/png;base64," + base64.b64encode(png).decode() if png else None


def file_art(path) -> str | None:
    if sys.platform != "win32":
        return None
    mtime = 0
    if not str(path).startswith("shell:"):  # a Store app is not a file
        try:
            mtime = int(os.stat(path).st_mtime)
        except OSError:
            return None
    return _cached_icon(str(path), mtime)


def borrowed(link: str, target: str, args: str) -> bool:
    """A shortcut that only passes arguments to another program (a web app in a browser): that program
    being open says nothing about this key."""
    return bool(args) and Path(target).stem.lower() not in Path(link).stem.lower()


@functools.lru_cache(maxsize=256)
def link_target(path: str) -> str | None:
    """Where a .lnk shortcut points."""
    if sys.platform != "win32" or not path.lower().endswith(".lnk"):
        return path
    from .mixer import GUID, _call, _get, _release

    ole32 = ctypes.OleDLL("ole32")
    ctypes.WinDLL("ole32").CoInitializeEx(None, 0)
    link, persist = c_void_p(), None
    try:
        ole32.CoCreateInstance(byref(GUID("00021401-0000-0000-C000-000000000046")), None, 1,
                               byref(GUID("000214F9-0000-0000-C000-000000000046")), byref(link))
        iid = GUID("0000010B-0000-0000-C000-000000000046")  # IPersistFile
        persist = _get(link, 0, byref(iid), types=(POINTER(GUID),))
        _call(persist, 5, path, 0, types=(wintypes.LPCWSTR, wintypes.DWORD))
        buf = ctypes.create_unicode_buffer(1024)
        _call(link, 3, buf, 1024, None, 0, types=(wintypes.LPWSTR, ctypes.c_int, c_void_p, wintypes.DWORD))
        args = ctypes.create_unicode_buffer(1024)
        _call(link, 10, args, 1024, types=(wintypes.LPWSTR, ctypes.c_int))
        return buf.value if buf.value and not borrowed(path, buf.value, args.value) else None
    except OSError:
        return None
    finally:
        for obj in (persist, link):
            if obj:
                _release(obj)


# ---------- keys ----------
def key_file(button: dict, apps: dict) -> str | None:
    """The program a key starts: its first App step, or the first .exe or shortcut a command names in full."""
    for step in button.get("steps") or []:
        if "app" in step and step["app"] in apps:
            return str(apps[step["app"]][1])
        for arg in (step.get("run") or []):
            if arg.lower().endswith(_ICON_FILES) and os.path.isabs(arg) and os.path.isfile(arg):
                return arg
    return None


class Images:
    """Pictures the user picked for keys, as small PNG files next to macros.json."""

    def __init__(self, folder: Path):
        self.folder = folder

    def put(self, data) -> str | None:
        from PIL import Image
        if not isinstance(data, str) or len(data) > MAX_UPLOAD:
            return None
        try:
            image = Image.open(io.BytesIO(base64.b64decode(data, validate=True)), formats=["PNG", "JPEG"])
            if image.width > 1024 or image.height > 1024:
                return None
            image = image.convert("RGBA")
            image.thumbnail((SIZE, SIZE))
            png = _png(image)  # re-encoded: only pixels are kept
            name = hashlib.sha256(png).hexdigest()[:16]
            self.folder.mkdir(parents=True, exist_ok=True)
            path = self.folder / f"{name}.png"
            if not path.exists():
                if len(list(self.folder.glob("*.png"))) >= MAX_IMAGES:
                    return None
                path.write_bytes(png)
            return name
        except Exception:
            log.debug("deck picture refused", exc_info=True)
            return None

    def get(self, name) -> str | None:
        if not isinstance(name, str) or not _IMG_ID.fullmatch(name):
            return None
        try:
            return "data:image/png;base64," + base64.b64encode((self.folder / f"{name}.png").read_bytes()).decode()
        except OSError:
            return None


def add_art(view: dict, loaded_pages: list, launcher, images) -> dict:
    """Put "art" (a data: image) on the keys of a public_view that have one."""
    try:
        apps = launcher._scan() if launcher is not None else {}
        stored = {b.get("id"): b for p in loaded_pages for b in p["buttons"]}
        for page in view["pages"]:
            for out in page["buttons"]:
                button = stored.get(out.get("id"))
                if button is None:
                    continue
                art = images.get(button.get("img")) if images and button.get("img") else None
                if not art and (path := key_file(button, apps)):
                    art = file_art(path)
                if art:
                    out["art"] = art
    except Exception:  # pictures are decoration: the keys must always arrive
        log.debug("deck art failed", exc_info=True)
    return view


def running(pages: list, launcher, window_names: set) -> list[str]:
    """Ids of keys whose program has a window open."""
    apps = launcher._scan() if launcher is not None else {}
    out = []
    for page in pages:
        for button in page["buttons"]:
            path = key_file(button, apps)
            target = link_target(path) if path else None
            if target and Path(target).stem.lower() in window_names:
                out.append(button["id"])
    return out
