"""Windows only: the volume mixer, through the Core Audio COM interfaces (ctypes, no extra packages).

Rows are "master" (the default speakers) and one per program with sound; a program with several audio
sessions (browsers) is one row.
"""
import ctypes
import uuid
from ctypes import POINTER, byref, c_float, c_int, c_void_p, wintypes
from contextlib import contextmanager

from .winctl import app_name


class GUID(ctypes.Structure):
    _fields_ = [("b", ctypes.c_ubyte * 16)]

    def __init__(self, text: str):
        super().__init__((ctypes.c_ubyte * 16)(*uuid.UUID(text).bytes_le))


CLSID_ENUMERATOR = GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")
IID_ENUMERATOR = GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")
IID_ENDPOINT_VOLUME = GUID("5CDF2C82-841E-4546-9722-0CF74078229A")
IID_SESSION_MANAGER2 = GUID("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F")
IID_SESSION_CONTROL2 = GUID("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D")
IID_SIMPLE_VOLUME = GUID("87CE5498-68D6-44E5-9215-6DA47EF883D8")


def _call(obj, index, *args, types=()):
    """Call method `index` of a COM object's vtable; raises OSError on a failed HRESULT."""
    vtable = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
    method = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *types)(vtable[index])
    return method(obj, *args)


def _get(obj, index, *args, types=()):
    """A method whose last argument is an out interface pointer."""
    out = c_void_p()
    _call(obj, index, *args, byref(out), types=(*types, POINTER(c_void_p)))
    return out


def _read(obj, index, ctype):
    out = ctype()
    _call(obj, index, byref(out), types=(POINTER(ctype),))
    return out.value


def _release(obj):
    vtable = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
    ctypes.WINFUNCTYPE(wintypes.ULONG, c_void_p)(vtable[2])(obj)


@contextmanager
def _audio():
    """(speaker volume, [(row id, name, ISimpleAudioVolume)]); everything is released on exit."""
    ole32 = ctypes.OleDLL("ole32")
    ctypes.WinDLL("ole32").CoInitializeEx(None, 0)  # per thread: executor threads are reused, "already done" is fine
    made = []

    def keep(obj):
        made.append(obj)
        return obj

    try:
        enum = c_void_p()
        ole32.CoCreateInstance(byref(CLSID_ENUMERATOR), None, 23, byref(IID_ENUMERATOR), byref(enum))
        keep(enum)
        device = keep(_get(enum, 4, 0, 1, types=(c_int, c_int)))  # default render device, multimedia role

        def activate(iid):
            return keep(_get(device, 3, byref(iid), 23, None, types=(POINTER(GUID), wintypes.DWORD, c_void_p)))

        def query(obj, iid):
            return keep(_get(obj, 0, byref(iid), types=(POINTER(GUID),)))

        speakers = activate(IID_ENDPOINT_VOLUME)
        sessions = keep(_get(activate(IID_SESSION_MANAGER2), 5))
        apps = []
        for i in range(_read(sessions, 3, c_int)):
            control = keep(_get(sessions, 4, i, types=(c_int,)))
            if _read(control, 3, c_int) == 2:  # expired
                continue
            control2 = query(control, IID_SESSION_CONTROL2)
            pid = _read(control2, 14, wintypes.DWORD)
            name = app_name(pid) if pid else "System sounds"
            if name:
                apps.append((f"app:{name.lower()}", name, query(control, IID_SIMPLE_VOLUME)))
        yield speakers, apps
    finally:
        for obj in reversed(made):
            _release(obj)


class Mixer:
    def rows(self) -> list[dict]:
        with _audio() as (speakers, apps):
            rows = [{"id": "master", "name": "Everything", "volume": round(_read(speakers, 9, c_float) * 100),
                     "muted": bool(_read(speakers, 15, wintypes.BOOL))}]
            seen = set()
            for rid, name, vol in sorted(apps, key=lambda a: a[1].lower()):
                if rid not in seen:
                    seen.add(rid)
                    rows.append({"id": rid, "name": name, "volume": round(_read(vol, 4, c_float) * 100),
                                 "muted": bool(_read(vol, 6, wintypes.BOOL))})
            return rows

    def set(self, row_id: str, volume: int | None = None, muted: bool | None = None) -> bool:
        with _audio() as (speakers, apps):
            targets = [(speakers, 7, 14)] if row_id == "master" else [(v, 3, 5) for rid, _, v in apps if rid == row_id]
            for obj, set_volume, set_mute in targets:
                if volume is not None:
                    _call(obj, set_volume, max(0, min(100, volume)) / 100, None, types=(c_float, c_void_p))
                if muted is not None:
                    _call(obj, set_mute, muted, None, types=(wintypes.BOOL, c_void_p))
            return bool(targets)
