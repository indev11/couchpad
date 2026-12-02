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
