import ctypes
import struct
import string
from ctypes import wintypes

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x1, 0x2, 0x4
MOUSEEVENTF_WHEEL, MOUSEEVENTF_HWHEEL = 0x0800, 0x1000
_BTN_FLAGS = {  # button -> (down, up)
    "left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040),
}
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79

KEY_VK = {
    "esc": 0x1B, "tab": 0x09, "enter": 0x0D, "backspace": 0x08, "delete": 0x2E, "space": 0x20,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "home": 0x24, "end": 0x23, "pgup": 0x21, "pgdn": 0x22,
    "ctrl": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B,
    "comma": 0xBC, "period": 0xBE, "minus": 0xBD, "equals": 0xBB,
}
KEY_VK.update({f"f{i}": 0x6F + i for i in range(1, 13)})
KEY_VK.update({c: ord(c.upper()) for c in string.ascii_lowercase + string.digits})
_EXTENDED = {0x25, 0x26, 0x27, 0x28, 0x24, 0x23, 0x21, 0x22, 0x2E, 0x5B}

MEDIA_VK = {
    "play_pause": 0xB3, "next": 0xB0, "prev": 0xB1, "stop": 0xB2,
    "vol_up": 0xAF, "vol_down": 0xAE, "mute": 0xAD,
}


def build_text_inputs(s: str) -> list[tuple[int, int]]:
    """(wScan, flags) per UTF-16 code unit: one key down then one key up each."""
    units = struct.unpack(f"<{len(s.encode('utf-16-le')) // 2}H", s.encode("utf-16-le"))
    out = []
    for u in units:
        out += [(u, KEYEVENTF_UNICODE), (u, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)]
    return out


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def _send(*inputs: INPUT) -> None:
    arr = (INPUT * len(inputs))(*inputs)
    ctypes.windll.user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def _kb(vk=0, scan=0, flags=0) -> INPUT:
    return INPUT(INPUT_KEYBOARD, _U(ki=KEYBDINPUT(vk, scan, flags, 0, 0)))


def _mouse(flags, data=0) -> INPUT:
    return INPUT(INPUT_MOUSE, _U(mi=MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flags, 0, 0)))


class WinputBackend:
    def __init__(self, fullscreen_key: str = "f"):
        self.fullscreen_key = fullscreen_key
        try:  # per-monitor v2 DPI awareness so small moves are 1:1 on scaled monitors
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            pass  # unsupported or already set
        self._buttons: set[str] = set()
        self._keys: set[int] = set()

    def move_by(self, dx: int, dy: int) -> None:
        # Absolute SetCursorPos bypasses Windows pointer acceleration.
        u = ctypes.windll.user32
        p = wintypes.POINT()
        u.GetCursorPos(ctypes.byref(p))
        x0, y0 = u.GetSystemMetrics(SM_XVIRTUALSCREEN), u.GetSystemMetrics(SM_YVIRTUALSCREEN)
        x1, y1 = x0 + u.GetSystemMetrics(SM_CXVIRTUALSCREEN) - 1, y0 + u.GetSystemMetrics(SM_CYVIRTUALSCREEN) - 1
        u.SetCursorPos(max(x0, min(x1, p.x + int(dx))), max(y0, min(y1, p.y + int(dy))))

    def button(self, button: str, state: str) -> None:
        down, up = _BTN_FLAGS[button]
        if state == "down":
            self._buttons.add(button)
            _send(_mouse(down))
        else:
            self._buttons.discard(button)
            _send(_mouse(up))

    def wheel(self, dy: int, dx: int = 0) -> None:
        # positive dy = scroll up, positive dx = scroll right; 120 per notch
        for flag, n in ((MOUSEEVENTF_WHEEL, dy), (MOUSEEVENTF_HWHEEL, dx)):
            if n:
                _send(_mouse(flag, max(-2400, min(2400, int(n) * 120))))

    def _vk(self, vk: int, up: bool) -> INPUT:
        flags = (KEYEVENTF_EXTENDEDKEY if vk in _EXTENDED else 0) | (KEYEVENTF_KEYUP if up else 0)
        return _kb(vk=vk, flags=flags)

    def _tap(self, vk: int, mods: list[int] = ()) -> None:
        pressed = []
        try:
            for m in mods:
                _send(self._vk(m, False))
                pressed.append(m)
                self._keys.add(m)
            self._keys.add(vk)
            _send(self._vk(vk, False), self._vk(vk, True))
            self._keys.discard(vk)
        finally:
            for m in reversed(pressed):
                _send(self._vk(m, True))
                self._keys.discard(m)

    def key(self, key: str, mods: list[str]) -> None:
        self._tap(KEY_VK[key], [KEY_VK[m] for m in mods])

    def text(self, s: str) -> None:
        if s:
            _send(*(_kb(scan=sc, flags=fl) for sc, fl in build_text_inputs(s)))

    def media(self, action: str) -> None:
        if action in MEDIA_VK:
            self._tap(MEDIA_VK[action])
        else:
            self.key({"seek_fwd": "right", "seek_back": "left", "fullscreen": self.fullscreen_key}[action], [])

    def release_all(self) -> None:
        for b in list(self._buttons):
            self.button(b, "up")
        for vk in list(self._keys):
            _send(self._vk(vk, True))
        self._keys.clear()
