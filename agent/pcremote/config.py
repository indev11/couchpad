import json
import os
import sys
from dataclasses import dataclass, fields
from pathlib import Path

from .protocol import KEY_NAMES

# The PC window's colours: name -> (--bg, --text) of the same block in web/style.css, for the native title bar.
THEMES = {"amber": ("#15110e", "#f6ede3"), "ember": ("#17100e", "#f8ebe6"), "rose": ("#170f13", "#f8eaf0"),
          "sage": ("#11130e", "#eff2e4"), "lagoon": ("#0c1314", "#e6f3f2"), "linen": ("#efe7dc", "#2a2019")}
# The logo in each colour: (tile, trackpad, touch dot), the --mark-* values in web/style.css.
MARKS = {"amber": ("#1c1713", "#342c25", "#f59c34"), "ember": ("#1f1613", "#382925", "#f4694a"),
         "rose": ("#1f151a", "#382830", "#ee7aa0"), "sage": ("#181b13", "#2c3125", "#a9c566"),
         "lagoon": ("#12191b", "#243134", "#3fc4b0"), "linen": ("#fffaf3", "#e6ddd0", "#98420a")}


@dataclass
class Config:
    port: int = 8765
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
