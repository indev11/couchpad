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


def test_correct_pin_ok_and_rotates():
    st = PairingState()
    old = st.pin
    assert st.try_pin(old) is PairResult.OK
    st.pin = "000000" if old != "000000" else "111111"  # avoid 1e-6 collision with old
    assert st.try_pin(old) is PairResult.WRONG


def test_lockout_after_five_wrong():
    c = Clock()
    st = PairingState(clock=c)
    old = st.pin
    bad = "000000" if old != "000000" else "111111"
    for _ in range(5):
        assert st.try_pin(bad) is PairResult.WRONG
    assert st.try_pin(old) is PairResult.LOCKED
    c.t = 61
    st.pin = "123456" if old != "123456" else "654321"  # avoid 1e-6 collision with old
    assert st.try_pin(old) is PairResult.WRONG
    assert st.try_pin(st.pin) is PairResult.OK
