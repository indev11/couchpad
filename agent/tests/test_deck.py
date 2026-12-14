import json

import pytest

from pcremote import deck
from pcremote.macros import MacroStore, public_view, validate_pages


def page(*buttons):
    return [{"id": "p1", "name": "n", "buttons": list(buttons)}]


def button(**kw):
    return {"id": "b1", "label": "L", "icon": "bolt", "color": "accent", "steps": [{"wait": 1}], **kw}


@pytest.mark.parametrize("step", [{"page": "p2"}, {"obs": "record"}, {"obs": "scene:Camera"}])
def test_new_phone_steps_are_valid(step):
    assert not validate_pages(page(button(steps=[step])), False)


@pytest.mark.parametrize("step", [{"page": ""}, {"obs": "scene:"}, {"obs": "quit"}, {"obs": 1}])
def test_bad_new_steps_are_refused(step):
    assert validate_pages(page(button(steps=[step])), False)


def test_picture_survives_a_save_and_old_files_load_unchanged(tmp_path):
    path = tmp_path / "macros.json"
    old = json.dumps({"version": 1, "pages": page(button())}).encode()
    path.write_bytes(old)
    store = MacroStore(path)
    loaded = store.load()
    assert not loaded.readonly and path.read_bytes() == old
    pages = public_view(loaded)["pages"]
    pages[0]["buttons"][0]["img"] = "0123456789abcdef"
    assert store.save(pages, loaded.rev).pages[0]["buttons"][0]["img"] == "0123456789abcdef"


def test_a_web_app_shortcut_does_not_borrow_its_browsers_state():
    assert deck.borrowed("Cinejoy.lnk", "C:/b/zen.exe", "-taskbar-tab 1")
    assert not deck.borrowed("Zen.lnk", "C:/b/zen.exe", "-new-window")
    assert not deck.borrowed("Files.lnk", "C:/b/explorer.exe", "")
