import inspect
import sys

import pytest

from pcremote import backends, protocol
from pcremote.backends import InputBackend
from pcremote.backends.lininput import LininputBackend
from pcremote.backends.macinput import MacinputBackend
from pcremote.backends.winput import WinputBackend

METHODS = [n for n, v in vars(InputBackend).items() if callable(v) and not n.startswith("_")]


@pytest.mark.parametrize("cls", [WinputBackend, MacinputBackend, LininputBackend])
def test_every_backend_has_the_protocol_methods(cls):
    assert set(METHODS) == {"move_by", "button", "wheel", "key", "text", "media", "release_all"}
    for name in METHODS:
        got = inspect.signature(getattr(cls, name))
        want = inspect.signature(getattr(InputBackend, name))
        assert list(got.parameters) == list(want.parameters), (cls.__name__, name)
    assert list(inspect.signature(cls.__init__).parameters) == ["self", "fullscreen_key"]


def test_backends_import_without_platform_libraries():
    # pyobjc / evdev are not installed here; importing the modules above must still work
    assert "Quartz" not in sys.modules and "evdev" not in sys.modules


@pytest.mark.parametrize("plat,cls", [("win32", "WinputBackend"), ("darwin", "MacinputBackend"),
                                       ("linux", "LininputBackend")])
def test_make_backend_dispatches_on_platform(monkeypatch, plat, cls):
    seen = []
    mod = {"win32": "winput", "darwin": "macinput", "linux": "lininput"}[plat]
    monkeypatch.setattr(sys, "platform", plat)
    monkeypatch.setattr(getattr(backends, mod), cls,
                        type(cls, (), {"__init__": lambda s, fullscreen_key: seen.append((cls, fullscreen_key))}))
    backends.make_backend("g")
    assert seen == [(cls, "g")]


def test_make_backend_unsupported_platform(monkeypatch):
    monkeypatch.setattr(sys, "platform", "plan9")
    with pytest.raises(RuntimeError):
        backends.make_backend()


def test_mac_and_linux_cover_every_protocol_key_and_media_name():
    from pcremote.backends import lininput, macinput
    assert protocol.KEY_NAMES <= set(macinput.KEYCODES)
    assert protocol.KEY_NAMES <= set(lininput.KEYS)
    assert {"play_pause", "next", "prev", "vol_up", "vol_down", "mute"} <= set(macinput.MEDIA_KEYS)
    assert {"play_pause", "next", "prev", "stop", "vol_up", "vol_down", "mute"} <= set(lininput.MEDIA)
