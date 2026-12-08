import json
import os
import sys
from dataclasses import dataclass, fields
from pathlib import Path

from .protocol import KEY_NAMES


@dataclass
class Config:
    port: int = 8765
    fullscreen_key: str = "f"
    gain: float = 1.0
    accel: float = 0.04
    allow_public: bool = False
    keep_awake: bool = True  # while a phone is connected
    pair_window_only: bool = True  # new phones only while the Couchpad window is open on the PC
    expire_days: int = 90  # forget a phone not seen for this long; 0 = never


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
        return c
    except (OSError, ValueError, AttributeError):
        return Config()
