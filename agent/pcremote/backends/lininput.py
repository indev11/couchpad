"""Linux input via a uinput virtual device (python-evdev). Written without a Linux box to test on.
Works on X11 and Wayland; needs write access to /dev/uinput (add the user to the `input` group or a udev rule)."""
import string

# protocol key name -> evdev KEY_* suffix
KEYS = {"esc": "ESC", "tab": "TAB", "enter": "ENTER", "backspace": "BACKSPACE", "delete": "DELETE",
        "space": "SPACE", "left": "LEFT", "up": "UP", "right": "RIGHT", "down": "DOWN", "home": "HOME",
        "end": "END", "pgup": "PAGEUP", "pgdn": "PAGEDOWN", "ctrl": "LEFTCTRL", "alt": "LEFTALT",
        "shift": "LEFTSHIFT", "win": "LEFTMETA", "comma": "COMMA", "period": "DOT", "minus": "MINUS", "equals": "EQUAL"}
KEYS.update({f"f{i}": f"F{i}" for i in range(1, 13)})
KEYS.update({c: c.upper() for c in string.ascii_lowercase + string.digits})
MEDIA = {"play_pause": "PLAYPAUSE", "next": "NEXTSONG", "prev": "PREVIOUSSONG", "stop": "STOPCD",
         "vol_up": "VOLUMEUP", "vol_down": "VOLUMEDOWN", "mute": "MUTE"}
# US-layout punctuation: char -> (KEY_ suffix, needs shift). uinput sends keys, not characters.
_PUNCT = {"-": "MINUS", "=": "EQUAL", "[": "LEFTBRACE", "]": "RIGHTBRACE", ";": "SEMICOLON",
          "'": "APOSTROPHE", "`": "GRAVE", "\\": "BACKSLASH", ",": "COMMA", ".": "DOT", "/": "SLASH", " ": "SPACE"}
_SHIFTED = dict(zip('_+{}:"~|<>?', "- = [ ] ; ' ` \\ , . /".split()))
_SHIFTED.update(zip("!@#$%^&*()", "1234567890"))


def char_keys(ch: str):
    """(key suffix, shift) for a character on a US layout, or None if uinput cannot type it."""
    if ch in string.ascii_lowercase + string.digits:
        return ch.upper(), False
    if ch in string.ascii_uppercase:
        return ch, True
    if ch in _PUNCT:
        return _PUNCT[ch], False
    if ch in _SHIFTED:
        base = _SHIFTED[ch]
        return (base.upper() if base.isdigit() else _PUNCT[base]), True
    return None


class LininputBackend:
    def __init__(self, fullscreen_key: str = "f"):
        from evdev import UInput, ecodes  # python-evdev; imported here so the package loads on other OSes
        self.fullscreen_key = fullscreen_key
        self._e = ecodes
        keys = [getattr(ecodes, f"KEY_{n}") for n in {*KEYS.values(), *MEDIA.values(), *_PUNCT.values()}]
        keys += [ecodes.BTN_LEFT, ecodes.BTN_RIGHT, ecodes.BTN_MIDDLE]
        self._ui = UInput({ecodes.EV_KEY: keys, ecodes.EV_REL: [ecodes.REL_X, ecodes.REL_Y, ecodes.REL_WHEEL, ecodes.REL_HWHEEL]},
                          name="couchpad")
        self._buttons: set[str] = set()
        self._keys: set[int] = set()

    def _emit(self, etype, code, value) -> None:
        self._ui.write(etype, code, value)
        self._ui.syn()

    def move_by(self, dx: int, dy: int) -> None:
        e = self._e
        self._ui.write(e.EV_REL, e.REL_X, int(dx))
        self._emit(e.EV_REL, e.REL_Y, int(dy))

    def button(self, button: str, state: str) -> None:
        code = {"left": self._e.BTN_LEFT, "right": self._e.BTN_RIGHT, "middle": self._e.BTN_MIDDLE}[button]
        (self._buttons.add if state == "down" else self._buttons.discard)(button)
        self._emit(self._e.EV_KEY, code, 1 if state == "down" else 0)

    def wheel(self, dy: int, dx: int = 0) -> None:
        for code, n in ((self._e.REL_WHEEL, dy), (self._e.REL_HWHEEL, dx)):
            if n:
                self._emit(self._e.EV_REL, code, max(-20, min(20, int(n))))

    def _tap(self, code: int, mods: list[int] = ()) -> None:
        pressed = []
        try:
            for m in mods:
                self._emit(self._e.EV_KEY, m, 1)
                pressed.append(m)
                self._keys.add(m)
            self._keys.add(code)
            self._emit(self._e.EV_KEY, code, 1)
            self._emit(self._e.EV_KEY, code, 0)
            self._keys.discard(code)
        finally:
            for m in reversed(pressed):
                self._emit(self._e.EV_KEY, m, 0)
                self._keys.discard(m)

    def _code(self, suffix: str) -> int:
        return getattr(self._e, f"KEY_{suffix}")

    def key(self, key: str, mods: list[str]) -> None:
        self._tap(self._code(KEYS[key]), [self._code(KEYS[m]) for m in mods])

    def text(self, s: str) -> None:
        # ponytail: US layout, ASCII only; other characters are skipped (needs an IME or wtype/ydotool to do better)
        for ch in s:
            k = char_keys(ch)
            if k:
                self._tap(self._code(k[0]), [self._code("LEFTSHIFT")] if k[1] else [])

    def media(self, action: str) -> None:
        if action in MEDIA:
            self._tap(self._code(MEDIA[action]))
        else:
            self.key({"seek_fwd": "right", "seek_back": "left", "fullscreen": self.fullscreen_key}[action], [])

    def release_all(self) -> None:
        for b in list(self._buttons):
            self.button(b, "up")
        for code in list(self._keys):
            self._emit(self._e.EV_KEY, code, 0)
        self._keys.clear()
