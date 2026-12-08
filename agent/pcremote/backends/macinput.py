"""macOS input via Quartz CGEvents. Written without a Mac to test on; needs Accessibility permission."""
import string

# ANSI virtual keycodes (Carbon HIToolbox/Events.h)
KEYCODES = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12,
    "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23,
    "9": 25, "7": 26, "8": 28, "0": 29, "o": 31, "u": 32, "i": 34, "p": 35, "l": 37, "j": 38, "k": 40,
    "n": 45, "m": 46, "comma": 43, "period": 47, "minus": 27, "equals": 24,
    "enter": 36, "tab": 48, "space": 49, "backspace": 51, "esc": 53, "delete": 117,
    "left": 123, "right": 124, "down": 125, "up": 126, "home": 115, "end": 119, "pgup": 116, "pgdn": 121,
    "ctrl": 59, "shift": 56, "alt": 58, "win": 55,
}
KEYCODES.update({f"f{i}": c for i, c in enumerate([122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111], 1)})
assert set(string.ascii_lowercase + string.digits) <= set(KEYCODES)
# NX_KEYTYPE_* values for system-defined media key events
MEDIA_KEYS = {"vol_up": 0, "vol_down": 1, "mute": 7, "play_pause": 16, "next": 17, "prev": 18}
# CGEventFlags masks for modifier keys
_FLAGS = {"shift": 0x20000, "ctrl": 0x40000, "alt": 0x80000, "win": 0x100000}


class MacinputBackend:
    def __init__(self, fullscreen_key: str = "f"):
        import Quartz  # pyobjc-framework-Quartz; imported here so the package loads on other OSes
        from AppKit import NSEvent
        self.fullscreen_key = fullscreen_key
        self._q, self._ns = Quartz, NSEvent
        self._buttons: set[str] = set()
        self._keys: set[int] = set()

    def accessibility_granted(self) -> bool:
        """Without this permission macOS drops our events silently; the first-run page should say so."""
        from ApplicationServices import AXIsProcessTrusted
        return bool(AXIsProcessTrusted())

    def _pos(self):
        return self._q.CGEventGetLocation(self._q.CGEventCreate(None))

    def _post(self, ev) -> None:
        self._q.CGEventPost(self._q.kCGHIDEventTap, ev)

    def move_by(self, dx: int, dy: int) -> None:
        q, p = self._q, self._pos()
        b = next(iter(self._buttons), None)  # held button: send drags so selection and drag-drop work
        kind = {None: q.kCGEventMouseMoved, "left": q.kCGEventLeftMouseDragged,
                "right": q.kCGEventRightMouseDragged}.get(b, q.kCGEventOtherMouseDragged)
        pt = (p.x + int(dx), p.y + int(dy))
        self._post(q.CGEventCreateMouseEvent(None, kind, pt, 0 if b in (None, "left") else 1 if b == "right" else 2))

    def button(self, button: str, state: str) -> None:
        q = self._q
        down = state == "down"
        kinds = {"left": (q.kCGEventLeftMouseDown, q.kCGEventLeftMouseUp, 0),
                 "right": (q.kCGEventRightMouseDown, q.kCGEventRightMouseUp, 1),
                 "middle": (q.kCGEventOtherMouseDown, q.kCGEventOtherMouseUp, 2)}[button]
        (self._buttons.add if down else self._buttons.discard)(button)
        self._post(q.CGEventCreateMouseEvent(None, kinds[0] if down else kinds[1], self._pos(), kinds[2]))

    def wheel(self, dy: int, dx: int = 0) -> None:
        q = self._q  # macOS counts a positive second axis as leftwards
        clamp = lambda n: max(-20, min(20, int(n)))
        self._post(q.CGEventCreateScrollWheelEvent(None, q.kCGScrollEventUnitLine, 2, clamp(dy), clamp(-dx)))

    def _key_event(self, code: int, down: bool, flags: int = 0) -> None:
        ev = self._q.CGEventCreateKeyboardEvent(None, code, down)
        self._q.CGEventSetFlags(ev, flags)
        self._post(ev)

    def key(self, key: str, mods: list[str]) -> None:
        flags = 0
        for m in mods:
            flags |= _FLAGS[m]
        code = KEYCODES[key]
        self._keys.add(code)
        try:
            self._key_event(code, True, flags)
            self._key_event(code, False, flags)
        finally:
            self._keys.discard(code)

    def text(self, s: str) -> None:
        for ch in s:
            for down in (True, False):
                ev = self._q.CGEventCreateKeyboardEvent(None, 0, down)
                self._q.CGEventKeyboardSetUnicodeString(ev, len(ch.encode("utf-16-le")) // 2, ch)
                self._post(ev)

    def _media_key(self, k: int) -> None:
        for down in (True, False):
            data = (k << 16) | ((0xA if down else 0xB) << 8)
            ev = self._ns.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
                14, (0, 0), 0xA00 if down else 0xB00, 0, 0, None, 8, data, -1)  # 14 = NSEventTypeSystemDefined
            self._post(ev.CGEvent())

    def media(self, action: str) -> None:
        if action in MEDIA_KEYS:
            self._media_key(MEDIA_KEYS[action])
        elif action == "stop":
            self._media_key(MEDIA_KEYS["play_pause"])  # macOS has no stop key
        else:
            self.key({"seek_fwd": "right", "seek_back": "left", "fullscreen": self.fullscreen_key}[action], [])

    def release_all(self) -> None:
        for b in list(self._buttons):
            self.button(b, "up")
        for code in list(self._keys):
            self._key_event(code, False)
        self._keys.clear()
