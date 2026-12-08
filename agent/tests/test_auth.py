import json
from pcremote.auth import DeviceStore, PairingState, PairResult


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_token_roundtrip_and_hashed_on_disk(tmp_path):
    p = tmp_path / "devices.json"
    s = DeviceStore(p)
    tok = s.add("phone")
    d = s.verify(tok)
    assert d and d.name == "phone"
    assert tok not in p.read_text()


def test_store_survives_restart(tmp_path):
    p = tmp_path / "devices.json"
    tok = DeviceStore(p).add("phone")
    assert DeviceStore(p).verify(tok).name == "phone"


def test_revoke_invalidates_token(tmp_path):
    s = DeviceStore(tmp_path / "devices.json")
    tok = s.add("phone")
    assert s.revoke(s.list()[0].id) is True
    assert s.verify(tok) is None
    assert s.revoke("nope") is False


def test_bad_tokens_and_corrupt_file(tmp_path):
    p = tmp_path / "devices.json"
    p.write_text("{not json")
    s = DeviceStore(p)
    assert s.list() == [] and s.verify("") is None and s.verify(None) is None
    s.add("x")
    assert s.verify("wrong") is None


def test_pin_is_six_digits():
    pin = PairingState().pin
    assert len(pin) == 6 and pin.isdigit()


def _pins(monkeypatch, *pins):
    it = iter(pins)
    monkeypatch.setattr("pcremote.auth._new_pin", lambda: next(it))


def test_correct_pin_ok_and_rotates(monkeypatch):
    _pins(monkeypatch, "111111", "222222")
    st = PairingState()
    assert st.try_pin("111111") is PairResult.OK
    assert st.pin == "222222"
    assert st.try_pin("111111") is PairResult.WRONG


def test_lockout_after_five_wrong(monkeypatch):
    _pins(monkeypatch, "111111", "222222", "333333")
    c = Clock()
    st = PairingState(clock=c)
    for _ in range(5):
        assert st.try_pin("000000") is PairResult.WRONG
    assert st.try_pin("111111") is PairResult.LOCKED
    c.t = 61
    assert st.pin == "222222"
    assert st.try_pin("111111") is PairResult.WRONG
    assert st.try_pin("222222") is PairResult.OK


def test_total_failure_cap_disables_pairing_forever(monkeypatch):
    _pins(monkeypatch, *[f"{i:06d}" for i in range(1, 20)])
    c = Clock()
    st = PairingState(clock=c, max_failures=2, max_total_failures=4)
    for _ in range(4):
        st.try_pin("x")
        c.t += 100  # lockouts expire
    assert st.try_pin(st._pin) is PairResult.DISABLED
    c.t += 10_000
    assert st.try_pin(st._pin) is PairResult.DISABLED


def test_on_event_lock_and_disabled(monkeypatch):
    ev = []
    c = Clock()
    st = PairingState(clock=c, max_failures=2, max_total_failures=4, on_event=ev.append)
    st.try_pin("x"); assert ev == []
    st.try_pin("x"); assert ev == ["locked"]
    c.t += 100
    st.try_pin("x"); st.try_pin("x")
    assert ev == ["locked", "disabled"]


def test_transient_oserror_keeps_last_good_rows(tmp_path, monkeypatch):
    from pathlib import Path
    s = DeviceStore(tmp_path / "devices.json")
    tok = s.add("phone")
    assert s.verify(tok)
    orig = Path.read_text

    def boom(self, *a, **k):
        raise PermissionError("locked by os.replace")
    monkeypatch.setattr(Path, "read_text", boom)
    assert s.verify(tok) is not None
    monkeypatch.setattr(Path, "read_text", orig)
    (tmp_path / "devices.json").unlink()
    assert s.verify(tok) is None  # genuinely missing file means empty


def test_revoked_token_not_resurrected_by_transient_read_error(tmp_path, monkeypatch):
    from pathlib import Path
    s = DeviceStore(tmp_path / "devices.json")
    tok = s.add("phone")
    assert s.verify(tok)
    assert s.revoke(s.list()[0].id)

    def boom(self, *a, **k):
        raise PermissionError("locked")
    monkeypatch.setattr(Path, "read_text", boom)
    assert s.verify(tok) is None


def test_rotate_changes_pin(monkeypatch):
    pins = iter(["111111", "222222"])
    monkeypatch.setattr("pcremote.auth._new_pin", lambda: next(pins))
    p = PairingState()
    p.rotate()
    assert p.pin == "222222" and p.try_pin("111111") is PairResult.WRONG


def test_unused_phones_expire_and_old_rows_start_counting_now(tmp_path):
    path = tmp_path / "devices.json"
    store = DeviceStore(path)
    old, new = store.add("old"), store.add("new")
    rows = json.loads(path.read_text())
    rows[0]["seen"] = "2000-01-01T00:00:00+00:00"
    del rows[1]["seen"]  # paired before "last seen" existed
    path.write_text(json.dumps(rows))
    store = DeviceStore(path)
    store.prune(0)
    assert [d.name for d in store.list()] == ["old", "new"] and store.list()[1].seen
    store.prune(90)
    assert [d.name for d in store.list()] == ["new"]
    assert store.verify(old) is None and store.verify(new).name == "new"


def test_touch_updates_last_seen(tmp_path):
    path = tmp_path / "devices.json"
    store = DeviceStore(path)
    token = store.add("p")
    rows = json.loads(path.read_text())
    rows[0]["seen"] = "2000-01-01T00:00:00+00:00"
    path.write_text(json.dumps(rows))
    store = DeviceStore(path)
    store.touch(token)
    assert store.verify(token).seen > "2020"
