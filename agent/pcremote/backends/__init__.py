import sys
from typing import Protocol


class InputBackend(Protocol):
    """What server.py and runner.py call. Every backend takes fullscreen_key in its constructor."""

    def move_by(self, dx: int, dy: int) -> None: ...
    def button(self, button: str, state: str) -> None: ...
    def wheel(self, dy: int, dx: int = 0) -> None: ...
    def key(self, key: str, mods: list[str]) -> None: ...
    def text(self, s: str) -> None: ...
    def media(self, action: str) -> None: ...
    def release_all(self) -> None: ...


def make_backend(fullscreen_key: str = "f") -> InputBackend:
    """Pick the backend by sys.platform. Platform libraries are imported only inside the chosen backend."""
    if sys.platform == "win32":
        from .winput import WinputBackend as B
    elif sys.platform == "darwin":
        from .macinput import MacinputBackend as B
    elif sys.platform.startswith("linux"):
        from .lininput import LininputBackend as B
    else:
        raise RuntimeError(f"Unsupported platform: {sys.platform}")
    return B(fullscreen_key=fullscreen_key)
