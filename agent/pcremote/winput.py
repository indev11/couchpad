"""Compatibility shim: the Windows backend moved to pcremote.backends.winput (remove after one release)."""
from .backends.winput import *  # noqa: F401,F403
from .backends.winput import KEY_VK, MEDIA_VK, WinputBackend, build_text_inputs  # noqa: F401
