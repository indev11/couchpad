"""Windows power, lock and admin-window state. All calls are no-ops elsewhere."""
import ctypes
import sys
from ctypes import wintypes

_CONTINUOUS, _SYSTEM, _DISPLAY = 0x80000000, 0x00000001, 0x00000002


def keep_awake(on: bool) -> None:
    """Hold the PC and screen awake while on. Per thread: call it from the same thread every time."""
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetThreadExecutionState(_CONTINUOUS | ((_SYSTEM | _DISPLAY) if on else 0))


def input_desktop() -> str | None:
    """Name of the desktop that receives input ("Default" normally), or None when we may not even open it."""
    u = ctypes.WinDLL("user32")
    u.OpenInputDesktop.restype = ctypes.c_void_p
    u.CloseDesktop.argtypes = [ctypes.c_void_p]
    u.GetUserObjectInformationW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                            ctypes.c_void_p]
    desk = u.OpenInputDesktop(0, False, 0x0001)  # DESKTOP_READOBJECTS
    if not desk:
        return None
    try:
        name = ctypes.create_unicode_buffer(64)
        ok = u.GetUserObjectInformationW(desk, 2, name, ctypes.sizeof(name), None)  # UOI_NAME
        return name.value if ok else "Default"
    finally:
        u.CloseDesktop(desk)


def is_locked() -> bool:
    """True when input cannot reach the desktop: lock screen or an administrator (UAC) prompt.

    An administrator process can sometimes open those desktops, so the name decides, not just the opening.
    """
    return sys.platform == "win32" and (input_desktop() or "").lower() != "default"


def is_elevated(pid: int) -> bool:
    """True when that process runs as administrator. False when we cannot tell."""
    k, a = ctypes.WinDLL("kernel32"), ctypes.WinDLL("advapi32")
    k.OpenProcess.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    a.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    a.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                      ctypes.POINTER(wintypes.DWORD)]
    process = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:
        return False
    token, value, size = wintypes.HANDLE(), wintypes.DWORD(), wintypes.DWORD()
    try:
        if not a.OpenProcessToken(process, 0x0008, ctypes.byref(token)):  # TOKEN_QUERY
            return False
        ok = a.GetTokenInformation(token, 20, ctypes.byref(value), 4, ctypes.byref(size))  # TokenElevation
        k.CloseHandle(token)
        return bool(ok and value.value)
    finally:
        k.CloseHandle(process)


def admin_in_front() -> bool:
    """True when the window in front runs as administrator and we do not: Windows then drops our mouse and keys."""
    if sys.platform != "win32" or ctypes.windll.shell32.IsUserAnAdmin():
        return False
    return foreground_elevated()


def foreground_elevated() -> bool:
    """True when the window in front runs as administrator."""
    u = ctypes.WinDLL("user32")
    u.GetForegroundWindow.restype = wintypes.HWND
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    pid = wintypes.DWORD()
    u.GetWindowThreadProcessId(u.GetForegroundWindow(), ctypes.byref(pid))
    return bool(pid.value) and is_elevated(pid.value)
