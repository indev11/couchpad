import copy
import json

import pytest

from pcremote.macros import MacroError, MacroStore, public_view, validate_pages


@pytest.fixture
def path(tmp_path):
    return tmp_path / "macros.json"


@pytest.fixture
def store(path):
    return MacroStore(path)


def btn(**kw):
    return {"id": "x1", "label": "L", "icon": "bolt", "color": "accent",
            "steps": [{"key": "a", "mods": []}], **kw}


def write(path, pages, version=1):
    path.write_text(json.dumps({"version": version, "pages": pages}), encoding="utf-8")


def page(*buttons):
    return {"id": "p1", "name": "Main", "buttons": list(buttons)}


def find(loaded, label):
    return next(b for p in loaded.pages for b in p["buttons"] if b["label"] == label)


def test_missing_file_creates_seeds(store, path):
    loaded = store.load()
    assert path.exists()
    assert [p["name"] for p in loaded.pages] == ["Windows", "Power"]
    view = public_view(loaded)
    assert [len(p["buttons"]) for p in view["pages"]] == [6, 2]
    assert [sum(b["protected"] for b in p["buttons"]) for p in view["pages"]] == [0, 2]
    assert not loaded.readonly and loaded.warning is None
    assert store.load().rev == loaded.rev


def test_corrupt_file_renamed_not_overwritten(store, path):
    path.write_bytes(b"{not json")
    loaded = store.load()
    moved = list(path.parent.glob("macros.json.corrupt-*"))
    assert len(moved) == 1 and moved[0].read_bytes() == b"{not json"
    assert json.loads(path.read_text())["version"] == 1
    assert moved[0].name in loaded.warning and not loaded.readonly


def test_wrong_version_or_shape_is_corrupt(store, path):
    write(path, [], version=2)
    store.load()
    path.write_text('{"version":1}')
    store.load()
    path.write_text("[]")
    store.load()
    assert len(list(path.parent.glob("macros.json.corrupt-*"))) == 3


def test_invalid_button_makes_readonly(store, path):
    bad = btn(id="bad", label="Bad", steps=[{"run": "notalist"}])
    write(path, [page(btn(), bad)])
    before = path.read_bytes()
    loaded = store.load()
    assert loaded.readonly and loaded.warning
    assert [b["id"] for b in loaded.pages[0]["buttons"]] == ["x1"]  # invalid omitted
    assert [b["id"] for b in public_view(loaded)["pages"][0]["buttons"]] == ["x1"]
    assert path.read_bytes() == before
    assert store.button("x1")["label"] == "L" and store.button("bad") is None
    with pytest.raises(MacroError) as e:
        store.save(loaded.pages, loaded.rev)
    assert e.value.reason == "readonly"
    assert path.read_bytes() == before


def test_validate_limits():
    assert validate_pages([page(btn())], False) == []
    pages = lambda *b: [page(*b)]
    cases = [
        [page(btn()) for _ in range(9)],
        [{"id": f"p{i}", "name": "n", "buttons": [btn(id=f"b{i}_{j}") for j in range(33)]} for i in range(8)],
        pages(btn(steps=[{"wait": 1}] * 13)),
        pages(btn(label="x" * 25)),
        pages(btn(steps=[{"text": "x" * 301}])),
        pages(btn(steps=[{"wait": 2001}])),
        pages(btn(steps=[{"wait": 2000}] * 3)),
        pages(btn(steps=[{"url": "ftp://x"}])),
        pages(btn(steps=[{"app": "nothex"}])),
        pages(btn(steps=[{"key": "nope", "mods": []}])),
        pages(btn(steps=[{"key": "a", "mods": ["hyper"]}])),
        pages(btn(steps=[{"media": "nope"}])),
        pages(btn(steps=[{"key": "a", "text": "x"}])),
        pages(btn(color="pink")),
        [page(btn(), btn())],  # duplicate id
        pages(btn(steps=[{"run": ["x"]}])),  # protected not allowed
    ]
    for c in cases:
        assert validate_pages(c, False), c
    assert validate_pages([page(btn(steps=[{"run": ["x"], "timeout": 301}]))], True)
    assert validate_pages([page(btn(steps=[{"run": ["x"], "timeout": 300, "cwd": "C:\\"}]))], True) == []
    assert validate_pages([page(btn(steps=[{"script": ""}]))], True)
    assert validate_pages([page(btn(steps=[{"run": []}]))], True)
    ok = [{"url": "https://a.b"}, {"app": "0123456789ab"}, {"media": "mute"}, {"text": "hi"}, {"key": "comma", "mods": ["ctrl"]}]
    assert validate_pages(pages(btn(steps=ok)), False) == []


def test_validation_errors_never_echo_commands():
    errs = validate_pages([page(btn(steps=[{"run": ["SECRETCMD", 5]}]), btn(id="y", steps=[{"script": 7, "cwd": "SECRETCWD"}]))], True)
    assert errs and "SECRET" not in " ".join(errs)


def test_public_view_hides_command_text(store):
    text = json.dumps(public_view(store.load()))
    for word in ("rundll32", "LockWorkStation", "powrprof", "SetSuspendState"):
        assert word not in text


def test_save_assigns_ids_and_round_trips(store, path):
    loaded = store.load()
    pages = [{"name": "Two", "buttons": [{"label": "Hi", "steps": [{"text": "hi"}]}]}]
    saved = store.save(pages, loaded.rev)
    b = saved.pages[0]["buttons"][0]
    assert saved.pages[0]["id"] and b["id"] and b["color"] == "accent" and b["icon"] == "bolt"
    again = store.load()
    assert again.pages == saved.pages and again.rev == saved.rev
    assert find(store.save(copy.deepcopy(again.pages), again.rev), "Hi")["id"] == b["id"]


def test_save_stale_rev_refused_file_unchanged(store, path):
    loaded = store.load()
    data = json.loads(path.read_text())
    data["pages"][0]["buttons"].append(btn(id="hand", label="Hand", steps=[{"run": ["calc.exe"]}]))
    path.write_text(json.dumps(data))
    before = path.read_bytes()
    with pytest.raises(MacroError) as e:
        store.save(loaded.pages, loaded.rev)
    assert e.value.reason == "stale"
    assert path.read_bytes() == before


def test_save_keeps_protected_steps_from_file(store):
    loaded = store.load()
    stored = copy.deepcopy(find(loaded, "Lock PC"))
    phone = public_view(loaded)["pages"]
    lock = next(b for b in phone[1]["buttons"] if b["label"] == "Lock PC")  # the Power page
    assert "steps" not in lock
    lock["label"] = "Lock It"
    lock["steps"] = [{"text": "evil"}]  # ignored
    saved = store.save(phone, loaded.rev)
    new = find(saved, "Lock It")
    assert new["steps"] == stored["steps"] and new["id"] == stored["id"]
    assert store.button(stored["id"])["steps"] == stored["steps"]


def test_save_rejects_new_run_step(store, path):
    loaded = store.load()
    before = path.read_bytes()
    for mutate in (
        lambda ps: ps[0]["buttons"][0].update(steps=[{"run": ["calc.exe"]}]),
        lambda ps: ps[0]["buttons"][0].update(steps=[{"script": "C:\\x.ps1"}]),
        lambda ps: ps[0]["buttons"].append(btn(id="unknown", steps=[{"run": ["calc.exe"]}])),
        lambda ps: ps[0]["buttons"].append(btn(steps=[{"run": ["calc.exe"]}])),  # no id
    ):
        pages = public_view(loaded)["pages"]
        mutate(pages)
        with pytest.raises(MacroError) as e:
            store.save(pages, loaded.rev)
        assert e.value.reason == "invalid" and "calc" not in e.value.detail
        assert path.read_bytes() == before


def test_save_invalid_writes_nothing(store, path):
    loaded = store.load()
    before = path.read_bytes()
    pages = public_view(loaded)["pages"]
    pages[0]["buttons"][0]["label"] = "x" * 25
    with pytest.raises(MacroError) as e:
        store.save(pages, loaded.rev)
    assert e.value.reason == "invalid"
    assert path.read_bytes() == before


def test_phone_can_delete_and_move_protected_button(store):
    loaded = store.load()
    pages = public_view(loaded)["pages"][1:]  # the Power page
    btns = pages[0]["buttons"]
    lock = next(b for b in btns if b["label"] == "Lock PC")
    sleep = next(b for b in btns if b["label"] == "Sleep")
    pages[0]["buttons"] = [sleep] + [b for b in btns if b["label"] not in ("Lock PC", "Sleep")]
    pages.append({"name": "Other", "buttons": [lock]})
    saved = store.save(pages, loaded.rev)
    assert saved.pages[0]["buttons"][0]["label"] == "Sleep"
    assert saved.pages[1]["buttons"][0]["steps"][0]["run"][0] == "rundll32.exe"
    pages = public_view(saved)["pages"]
    pages[1]["buttons"] = []
    saved = store.save(pages, saved.rev)
    assert store.button(lock["id"]) is None


def test_atomic_write_leaves_no_temp_file(store, path):
    loaded = store.load()
    store.save(public_view(loaded)["pages"], loaded.rev)
    assert sorted(p.name for p in path.parent.iterdir()) == ["macros.json"]


def test_hand_written_missing_ids_assigned_and_persisted(store, path):
    raw = {"version": 1, "pages": [{"name": "Mine", "buttons": [
        {"label": "Backup", "steps": [{"run": ["robocopy.exe", "a", "b"], "timeout": 60, "cwd": "C:\\"}]}]}]}
    path.write_text(json.dumps(raw))
    loaded = store.load()
    assert not loaded.readonly
    b = loaded.pages[0]["buttons"][0]
    assert b["id"] and loaded.pages[0]["id"]
    on_disk = json.loads(path.read_text())
    assert on_disk["pages"][0]["buttons"][0]["steps"] == raw["pages"][0]["buttons"][0]["steps"]
    assert "color" not in on_disk["pages"][0]["buttons"][0]  # nothing normalized
    assert list(on_disk["pages"][0]["buttons"][0]) == ["label", "steps", "id"]
    assert store.load().rev == loaded.rev and store.button(b["id"])["steps"] == b["steps"]
    assert public_view(loaded)["pages"][0]["buttons"][0]["protected"] is True


def test_missing_ids_with_invalid_button_stay_untouched(store, path):
    write(path, [{"name": "P", "buttons": [{"label": "ok", "steps": [{"text": "a"}]},
                                           {"label": "bad", "steps": [{"run": "x"}]}]}])
    before = path.read_bytes()
    loaded = store.load()
    assert loaded.readonly and path.read_bytes() == before
    public_view(loaded)


def test_nameless_or_odd_pages_never_crash(store, path):
    write(path, [{"id": "p", "buttons": [btn()]}])
    loaded = store.load()
    assert loaded.readonly
    public_view(loaded)
    for pages in ([{"id": "p", "name": 5, "buttons": [btn()]}], [{"buttons": [btn()]}]):
        write(path, pages)
        public_view(store.load())


def test_null_and_empty_ids_treated_as_missing_on_save(store, path):
    loaded = store.load()
    pages = public_view(loaded)["pages"]
    pages[0]["id"] = None
    pages[0]["buttons"][0]["id"] = None
    pages[0]["buttons"][1]["id"] = ""
    pages.append({"id": "", "name": "Two", "buttons": [{"id": None, "label": "n", "steps": [{"text": "a"}]}]})
    saved = store.save(pages, loaded.rev)
    ids = [x["id"] for p in saved.pages for x in [p, *p["buttons"]]]
    assert all(isinstance(i, str) and i for i in ids) and len(set(ids)) == len(ids)
    assert not store.load().readonly


NASTY = [None, [], {}, [[]], [{}], "x", 0, 1.5, True, 10 ** 400, float("nan"), [None], {"a": 1}]


def _mutations():
    base = lambda: [page(btn())]
    yield None
    yield from NASTY
    for v in NASTY:
        yield [v]
        yield [{"id": v, "name": "n", "buttons": []}]
        yield [{"id": "p", "name": v, "buttons": []}]
        yield [{"id": "p", "name": "n", "buttons": v}]
        yield [{"id": "p", "name": "n", "buttons": [v]}]
        for field in ("id", "label", "icon", "color", "steps"):
            ps = base()
            ps[0]["buttons"][0][field] = v
            yield ps
        for step in ({"key": v}, {"key": "a", "mods": v}, {"key": "a", "mods": [v]}, {"media": v},
                     {"wait": v}, {"url": v}, {"app": v}, {"text": v}, {"run": v}, {"run": [v]},
                     {"script": v}, {"run": ["x"], "cwd": v}, {"run": ["x"], "timeout": v}, v):
            ps = base()
            ps[0]["buttons"][0]["steps"] = [step]
            yield ps
    ps = base()
    ps[0]["buttons"][0]["steps"] = [{"url": "http://[bad"}]
    yield ps


def test_save_never_raises_anything_but_macroerror(store, path):
    loaded = store.load()
    before = path.read_bytes()
    for pages in _mutations():
        try:
            store.save(pages, loaded.rev)
        except MacroError as e:
            assert e.reason == "invalid"
            assert path.read_bytes() == before, pages
        else:  # accepted payloads must leave a loadable, non-readonly file
            assert not store.load().readonly
            path.write_bytes(before)


def test_hand_written_nasty_file_never_raises(store, path):
    for pages in _mutations():
        if not isinstance(pages, list):
            continue
        path.write_text(json.dumps({"version": 1, "pages": pages}).replace("NaN", "null"))
        loaded = store.load()
        public_view(loaded)
        store.button("x1")
        path.unlink(missing_ok=True)
        for f in path.parent.glob("macros.json.corrupt-*"):
            f.unlink()


def test_public_view_whitelists_button_fields(store, path):
    write(path, [page(btn(note="C:/secret", steps=[{"key": "a", "mods": []}]),
                      btn(id="x2", note="s", steps=[{"run": ["a.exe"]}]))])
    b = public_view(store.load())["pages"][0]["buttons"]
    assert set(b[0]) == {"id", "label", "icon", "color", "protected", "steps"}
    assert set(b[1]) == {"id", "label", "icon", "color", "protected"}


def test_bom_file_loads_and_non_ascii_round_trips(store, path):
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps({"version": 1, "pages": [page(btn(label="Caf\u00e9 \u2615"))]}).encode())
    cur = store.load()
    assert not cur.readonly and cur.warning is None and cur.pages[0]["buttons"][0]["label"] == "Caf\u00e9 \u2615"
    pages = [{"id": "p1", "name": "\u00dcber", "buttons": [{"id": "x1", "label": "Caf\u00e9 \u2615", "icon": "bolt", "color": "accent", "steps": [{"text": "\u00e9"}]}]}]
    store.save(pages, cur.rev)
    text = path.read_text(encoding="utf-8")
    assert "\u00dcber" in text and "\\u" not in text
    assert store.load().pages[0]["name"] == "\u00dcber"


def test_key_names_match_web_list():
    import pathlib
    from pcremote.protocol import KEY_NAMES
    import subprocess, shutil
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    js = pathlib.Path(__file__).parents[2] / "web" / "macros.js"
    out = subprocess.run([node, "--input-type=module", "-e",
                          f"import('{js.as_uri()}').then(m=>console.log(JSON.stringify(m.KEY_NAMES)))"],
                         capture_output=True, text=True, check=True).stdout
    web = json.loads(out)
    assert len(web) == len(set(web)) == len(KEY_NAMES)
    assert set(web) == set(KEY_NAMES)


def _deny(*a, **k):
    raise PermissionError("denied")


def test_load_survives_write_back_failure_as_readonly(store, path, monkeypatch):
    b = btn()
    del b["id"]
    write(path, [page(b)])
    monkeypatch.setattr("pcremote.macros.os.replace", _deny)
    cur = store.load()
    assert cur.readonly and "could not write" in cur.warning
    assert not list(path.parent.glob("*.tmp"))


def test_load_survives_quarantine_and_seed_failure(store, path, monkeypatch):
    path.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr("pcremote.macros.os.replace", _deny)
    cur = store.load()
    assert cur.readonly and cur.warning and cur.pages
    assert not list(path.parent.glob("*.tmp"))


def test_load_deeply_nested_json_is_quarantined_not_crash(store, path):
    path.write_text("[" * 100000, encoding="utf-8")
    assert store.load().warning


def test_save_write_failure_is_write_failed(store, monkeypatch):
    cur = store.load()
    monkeypatch.setattr("pcremote.macros.os.replace", _deny)
    with pytest.raises(MacroError) as e:
        store.save(cur.pages, cur.rev)
    assert e.value.reason == "write_failed"
    assert not list(store.path.parent.glob("*.tmp"))


@pytest.mark.parametrize("u", [" https://x", "ht\ttps://x", "https://x y", "https://x\n", "https://x\x7f"])
def test_url_with_control_or_space_is_invalid(u):
    assert validate_pages([page(btn(steps=[{"url": u}]))], False)


def test_trusted_save_can_create_and_change_command_steps(store, path):
    cur = store.load()
    pages = json.loads(json.dumps(cur.pages[1:]))
    pages[0]["buttons"].append({"label": "Notes", "steps": [{"run": ["notepad.exe", "a b.txt"], "cwd": "C:\\x", "timeout": 20}]})
    lock = next(b for b in pages[0]["buttons"] if b["id"] == "b-lock")
    lock["steps"] = [{"script": "C:\\s\\lock.ps1"}]
    saved = store.save(pages, cur.rev, trusted=True)
    assert find(saved, "Notes")["steps"] == [{"run": ["notepad.exe", "a b.txt"], "cwd": "C:\\x", "timeout": 20}]
    assert find(store.load(), "Lock PC")["steps"] == [{"script": "C:\\s\\lock.ps1"}]


def test_untrusted_save_still_keeps_stored_command_steps(store):
    cur = store.load()
    pages = json.loads(json.dumps(cur.pages[1:]))
    next(b for b in pages[0]["buttons"] if b["id"] == "b-lock")["steps"] = [{"run": ["calc.exe"]}]
    store.save(pages, cur.rev)
    assert "calc.exe" not in store.path.read_text()


def test_trusted_save_still_validates_rev_and_shape(store, path):
    cur = store.load()
    before = path.read_bytes()
    with pytest.raises(MacroError) as e:
        store.save(cur.pages, "stale", trusted=True)
    assert e.value.reason == "stale"
    bad = [page(btn(steps=[{"run": "notalist"}]))]
    with pytest.raises(MacroError) as e:
        store.save(bad, cur.rev, trusted=True)
    assert e.value.reason == "invalid" and "bad run" in e.value.detail
    assert path.read_bytes() == before
