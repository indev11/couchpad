import base64
import io
import json
import os
import sys

import pytest
from PIL import Image

from pcremote import deck
from pcremote.macros import MacroStore, public_view, validate_pages


def png(size=64, colour=(200, 40, 40, 255)):
    out = io.BytesIO()
    Image.new("RGBA", (size, size), colour).save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode()


def page(*buttons):
    return [{"id": "p1", "name": "n", "buttons": list(buttons)}]


def button(**kw):
    return {"id": "b1", "label": "L", "icon": "bolt", "color": "accent", "steps": [{"wait": 1}], **kw}


def test_images_round_trip_and_are_shrunk(tmp_path):
    images = deck.Images(tmp_path / "img")
    name = images.put(png(512))
    data = base64.b64decode(images.get(name).split(",")[1])
    assert Image.open(io.BytesIO(data)).size == (deck.SIZE, deck.SIZE)


@pytest.mark.parametrize("bad", [None, 5, "not base64", base64.b64encode(b"<svg/>").decode(), "A" * (deck.MAX_UPLOAD + 4)])
def test_images_refuses_anything_else(tmp_path, bad):
    assert deck.Images(tmp_path / "img").put(bad) is None


@pytest.mark.parametrize("name", ["../../x", "0123", None, "g" * 16])
def test_images_get_only_takes_its_own_names(tmp_path, name):
    assert deck.Images(tmp_path).get(name) is None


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


def test_art_never_carries_command_text(tmp_path, monkeypatch):
    program = tmp_path / "secret-tool.exe"
    program.write_bytes(b"x")
    monkeypatch.setattr(deck, "file_art", lambda path: "data:image/png;base64,AAAA")
    store = MacroStore(tmp_path / "macros.json")
    store.path.write_text(json.dumps({"version": 1, "pages": page(button(steps=[{"run": [str(program), "--token=hunter2"]}]))}))
    loaded = store.load()
    view = deck.add_art(public_view(loaded), loaded.pages, None, None)
    sent = json.dumps(view)
    assert view["pages"][0]["buttons"][0]["art"] and "hunter2" not in sent and "secret-tool" not in sent


@pytest.mark.skipif(sys.platform != "win32", reason="Windows icons")
def test_windows_gives_a_real_icon():
    art = deck.file_art(os.path.join(os.environ["SystemRoot"], "System32", "notepad.exe"))
    image = Image.open(io.BytesIO(base64.b64decode(art.split(",")[1])))
    assert image.width >= 48 and image.convert("RGBA").getextrema()[3][1] == 255


def test_a_web_app_shortcut_does_not_borrow_its_browsers_state():
    assert deck.borrowed("Cinejoy.lnk", "C:/b/zen.exe", "-taskbar-tab 1")
    assert not deck.borrowed("Zen.lnk", "C:/b/zen.exe", "-new-window")
    assert not deck.borrowed("Files.lnk", "C:/b/explorer.exe", "")
