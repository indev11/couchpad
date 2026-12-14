"""What the PC knows about each key's state: which keys start a program that has a window open."""
import ctypes
import functools
import os
import sys
from ctypes import POINTER, byref, c_void_p, wintypes
from pathlib import Path

_PROGRAMS = (".exe", ".lnk", ".url", ".appref-ms")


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
            if arg.lower().endswith(_PROGRAMS) and os.path.isabs(arg) and os.path.isfile(arg):
                return arg
    return None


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
