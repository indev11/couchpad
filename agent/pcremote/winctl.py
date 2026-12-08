"""Windows only: the list of open windows (switch to or close one) and putting text on the clipboard."""
import ctypes
import time
from ctypes import wintypes
from pathlib import Path

from . import power

MAX_WINDOWS, MAX_TITLE = 40, 100
SKIP_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


def _dll(name):  # private handles: argtypes set here must not leak into other modules using ctypes.windll
    return ctypes.WinDLL(name, use_last_error=True)


user32, kernel32, dwmapi = _dll("user32"), _dll("kernel32"), _dll("dwmapi")
ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [ENUMPROC, wintypes.LPARAM]
for _name in ("IsWindowVisible", "IsWindow", "IsIconic", "SetForegroundWindow", "GetWindowTextLengthW"):
    getattr(user32, _name).argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindow.argtypes, user32.GetWindow.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.SetClipboardData.argtypes, user32.SetClipboardData.restype = [wintypes.UINT, wintypes.HANDLE], wintypes.HANDLE
kernel32.OpenProcess.argtypes, kernel32.OpenProcess.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
kernel32.GlobalAlloc.argtypes, kernel32.GlobalAlloc.restype = [wintypes.UINT, ctypes.c_size_t], wintypes.HGLOBAL
kernel32.GlobalLock.argtypes, kernel32.GlobalLock.restype = [wintypes.HGLOBAL], ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]


def app_name(pid: int) -> str:
    """"chrome.exe" -> "Chrome"; empty when Windows will not say."""
    h = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        if not kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return ""
        stem = Path(buf.value).stem
        return stem[:1].upper() + stem[1:]
    finally:
        kernel32.CloseHandle(h)


def _pid(hwnd) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def _on_taskbar(hwnd) -> bool:
    if not user32.IsWindowVisible(hwnd) or not user32.GetWindowTextLengthW(hwnd):
        return False
    ex = user32.GetWindowLongW(hwnd, -20)  # GWL_EXSTYLE
    if ex & 0x80 or (user32.GetWindow(hwnd, 4) and not ex & 0x40000):  # tool window; owned without APPWINDOW
        return False
    cloaked = wintypes.DWORD()
    dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
    cls = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, cls, 64)
    return not cloaked.value and cls.value not in SKIP_CLASSES


class Desk:
    def windows(self) -> list[dict]:
        found = []

        def visit(hwnd, _):
            if _on_taskbar(hwnd):
                found.append(hwnd)
            return len(found) < MAX_WINDOWS

        user32.EnumWindows(ENUMPROC(visit), 0)
        front, we_are_admin = user32.GetForegroundWindow(), bool(ctypes.windll.shell32.IsUserAnAdmin())
        out = []
        for hwnd in found:
            title = ctypes.create_unicode_buffer(MAX_TITLE + 1)
            user32.GetWindowTextW(hwnd, title, MAX_TITLE + 1)
            pid = _pid(hwnd)
            out.append({"id": hwnd, "app": app_name(pid) or "Window", "title": title.value, "front": hwnd == front,
                        "admin": not we_are_admin and power.is_elevated(pid)})
        return out

    def focus(self, hwnd: int) -> bool:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        # Windows only lets a background program change the front window right after input: tap Alt.
        user32.keybd_event(0x12, 0, 0, 0)
        user32.SetForegroundWindow(hwnd)
        user32.keybd_event(0x12, 0, 2, 0)
        time.sleep(0.05)
        return user32.GetForegroundWindow() == hwnd

    def close(self, hwnd: int) -> bool:
        return bool(user32.PostMessageW(hwnd, 0x0010, 0, 0))  # WM_CLOSE: the program may still ask to save

    def leave_admin(self) -> bool:
        """Give the front to the last ordinary window, else the desktop. Input to an administrator window is dropped
        by Windows, but we may still take the front away from it, and then the phone works again."""
        user32.GetShellWindow.restype = wintypes.HWND
        target = next((w["id"] for w in self.windows() if not w["admin"]), None)  # listed front to back
        return self.focus(target or user32.GetShellWindow())

    def set_clipboard(self, text: str) -> bool:
        data = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16-le", "replace") + b"\0\0"
        for _ in range(10):  # another program may hold the clipboard for a moment
            if user32.OpenClipboard(None):
                break
            time.sleep(0.02)
        else:
            return False
        try:
            user32.EmptyClipboard()
            handle = kernel32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
            if not handle:
                return False
            ctypes.memmove(kernel32.GlobalLock(handle), data, len(data))
            kernel32.GlobalUnlock(handle)
            if not user32.SetClipboardData(13, handle):  # CF_UNICODETEXT; on success Windows owns the memory
                kernel32.GlobalFree(handle)
                return False
            return True
        finally:
            user32.CloseClipboard()
