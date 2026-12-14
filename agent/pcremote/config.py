import json
import os
import sys
from dataclasses import dataclass, fields
from pathlib import Path

from .protocol import KEY_NAMES

# The PC window's colours: name -> (--bg, --text) of the same block in web/style.css, for the native title bar.
THEMES = {"amber": ("#1a1918", "#bcb8b2"), "ember": ("#141110", "#bab0ac"), "rose": ("#141012", "#baafb3"),
          "sage": ("#121210", "#b1b3a8"), "lagoon": ("#0e1212", "#aab4b3"), "linen": ("#e9e2d8", "#423831")}
# The logo in each colour: (tile, trackpad, touch dot), the --mark-* values in web/style.css.
MARKS = {"amber": ("#242321", "#2d2c29", "#d3a066"), "ember": ("#201c1b", "#2a2624", "#e8765a"),
         "rose": ("#201b1d", "#2a2527", "#e68aab"), "sage": ("#1d1d1a", "#262723", "#a9c566"),
         "lagoon": ("#191e1d", "#222827", "#4fbfae"), "linen": ("#d3cbc2", "#ded7cd", "#8f3f0a")}


@dataclass
class Config:
    port: int = 8765
    tls_port: int = 8766  # HTTPS
    require_secure: bool = False  # phones on the network must use HTTPS
    fullscreen_key: str = "f"
    gain: float = 1.5
    accel: float = 0.04
    allow_public: bool = False
    keep_awake: bool = True  # while a phone is connected
    pair_window_only: bool = True  # new phones only while the Couchpad window is open on the PC
    expire_days: int = 90  # forget a phone not seen for this long; 0 = never
    theme: str = "amber"  # colour of the PC window (each phone picks its own)
    obs: bool = False  # show OBS controls on phones
    obs_port: int = 4455
    obs_password: str = ""  # OBS keeps it in plain text too; never sent to a phone
    update_check: bool = True  # ask GitHub once a day whether there is a newer version, and say so
    auto_update: bool = False  # also install it, while no phone is connected


def _default_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ["APPDATA"]) / "pcremote"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "pcremote"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "pcremote"


def appdata_dir() -> Path:
    d = Path(os.environ.get("PCREMOTE_HOME") or _default_dir())
    d.mkdir(parents=True, exist_ok=True)
    return d


def load(path: Path | None = None) -> Config:
    path = path or appdata_dir() / "config.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        kw = {}
        for f in fields(Config):
            v = data.get(f.name)
            if f.type is float and isinstance(v, int) and not isinstance(v, bool):
                v = float(v)
            if type(v) is f.type:
                kw[f.name] = v
        c = Config(**kw)
        c.fullscreen_key = c.fullscreen_key.lower()
        if c.fullscreen_key not in KEY_NAMES:
            c.fullscreen_key = "f"
        if c.theme not in THEMES:
            c.theme = "amber"
        return c
    except (OSError, ValueError, AttributeError):
        return Config()
