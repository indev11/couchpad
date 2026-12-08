"""Windows power and lock state. Both calls are no-ops elsewhere."""
import ctypes
import sys

_CONTINUOUS, _SYSTEM, _DISPLAY = 0x80000000, 0x00000001, 0x00000002


def keep_awake(on: bool) -> None:
    """Hold the PC and screen awake while on. Per thread: call it from the same thread every time."""
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetThreadExecutionState(_CONTINUOUS | ((_SYSTEM | _DISPLAY) if on else 0))


def is_locked() -> bool:
    """True when input cannot reach the desktop: lock screen or an administrator (UAC) prompt."""
    if sys.platform != "win32":
        return False
    u = ctypes.windll.user32
    u.OpenInputDesktop.restype = ctypes.c_void_p
    desk = u.OpenInputDesktop(0, False, 0x0001)  # DESKTOP_READOBJECTS
    if not desk:
        return True
    u.CloseDesktop(ctypes.c_void_p(desk))
    return False
