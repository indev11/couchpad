import json
import string
from dataclasses import dataclass

KEY_NAMES = frozenset(
    ["esc", "tab", "enter", "backspace", "delete", "space", "up", "down", "left",
     "right", "home", "end", "pgup", "pgdn", "win", "comma", "period", "minus", "equals"]
    + [f"f{i}" for i in range(1, 13)]
    + list(string.ascii_lowercase + string.digits)
)
MODS = frozenset({"ctrl", "alt", "shift", "win"})
MEDIA = frozenset("play_pause next prev stop vol_up vol_down mute seek_fwd seek_back fullscreen".split())
LIM = 2000


@dataclass(frozen=True)
class Command:
    kind: str
    args: dict


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        raise ValueError
    return max(-LIM, min(LIM, v))


def _button(m):
    if m.get("button") not in ("left", "right", "middle"):
        raise ValueError
    return m["button"]


def _key(m):
    mods = m.get("mods", [])
    if m.get("key") not in KEY_NAMES or not isinstance(mods, list) or not set(mods) <= MODS:
        raise ValueError
    return {"key": m["key"], "mods": mods}


def _text(m):
    s = m.get("s")
    if not isinstance(s, str) or len(s) > 500:
        raise ValueError
    return {"s": s}


def _media(m):
    if m.get("action") not in MEDIA:
        raise ValueError
    return {"action": m["action"]}


def _btn_state(m):
    if m.get("state") not in ("down", "up"):
        raise ValueError
    return {"button": _button(m), "state": m["state"]}


_PARSERS = {
    "move": lambda m: {"dx": _num(m.get("dx")), "dy": _num(m.get("dy"))},
    "button": _btn_state,
    "click": lambda m: {"button": _button(m)},
    "scroll": lambda m: {"dy": _num(m.get("dy", 0)), "dx": _num(m.get("dx", 0))},
    "key": _key,
    "text": _text,
    "media": _media,
}


def parse(raw: str) -> Command | None:
    try:
        m = json.loads(raw)
        return Command(m["t"], _PARSERS[m["t"]](m))
    except (ValueError, TypeError, KeyError):
        return None
