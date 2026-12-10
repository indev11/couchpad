import json
import sys
from types import SimpleNamespace

import pytest

from pcremote import qr, unlock
from pcremote.unlock import b64

KEY = {"n": "abc", "e": "AQAB"}


def ran(code=0):
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        return SimpleNamespace(returncode=code)
    return calls, run


def request(plain=b"c" * 16 + b"hunter2", challenge=b"c" * 16, at=100.0):
    return json.dumps({"challenge": b64(challenge), "data": b64(plain), "at": at})


def test_password_only_from_a_fresh_request_with_the_right_challenge():
    same = lambda data: data  # stands in for the key
    assert unlock.password_from(request(), same, 101) == "hunter2"
    assert unlock.password_from(request(), same, 100 + unlock.LIFETIME + 1) is None  # stale
    assert unlock.password_from(request(plain=b"o" * 16 + b"hunter2"), same, 101) is None  # a recording
    assert unlock.password_from(request(plain=b"c" * 16 + b"a\nb"), same, 101) is None
    assert unlock.password_from(request(plain=b"c" * 16), same, 101) is None
    assert unlock.password_from("junk", same, 101) is None


def test_unlocker_limits_tries_and_passes_only_encrypted_bytes(tmp_path):
    calls, run = ran()
    now = [0.0]
    u = unlock.Unlocker(tmp_path, KEY, run=run, clock=lambda: now[0], tries=2, window=300)
    data = b64(b"x" * 256)
    assert u.start(b"c" * 16, "short") == "invalid" and not calls
    assert u.start(b"c" * 16, data) is None
    assert json.loads((tmp_path / unlock.REQUEST).read_text())["data"] == data
    assert calls[0] == ["schtasks", "/run", "/tn", unlock.TASK]
    assert u.start(b"c" * 16, data) is None
    assert u.start(b"c" * 16, data) == "wait" and len(calls) == 2
    now[0] = 301
    assert u.start(b"c" * 16, data) is None


def test_public_key_file_turns_it_on(tmp_path):
    assert unlock.public_key(tmp_path) is None
    (tmp_path / unlock.MARKER).write_text(json.dumps(KEY))
    assert unlock.public_key(tmp_path) == KEY


def test_the_task_runs_as_system_and_the_qr_names_the_key(tmp_path):
    assert "'S-1-5-18'" in unlock.task_script(tmp_path / "Couchpad.exe")
    assert qr.pairing_url("1.2.3.4", 1, "123456") == "http://1.2.3.4:1/#pin=123456"
    assert qr.pairing_url("1.2.3.4", 1, "123456", unlock.fingerprint(KEY)).endswith("&k=" + unlock.fingerprint(KEY))
    assert len(unlock.fingerprint(KEY)) == 43


def test_typing_lifts_the_curtain_then_replaces_what_was_there():
    log = []
    backend = SimpleNamespace(key=lambda k, mods: log.append((k, tuple(mods))), text=lambda s: log.append(s))
    unlock.type_password(backend, "pw", sleep=lambda s: None)
    assert log == [("backspace", ()), ("a", ("ctrl",)), ("backspace", ()), "pw", ("enter", ())]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows session API")
def test_an_unlocked_session_is_never_typed_into():
    import ctypes
    session = ctypes.c_ulong()
    k = ctypes.windll.kernel32
    k.ProcessIdToSessionId(k.GetCurrentProcessId(), ctypes.byref(session))
    assert unlock.session_locked(session.value) is False


async def test_a_phone_gets_a_fresh_challenge_for_each_unlock(aiohttp_client, tmp_path):
    from pcremote.auth import DeviceStore, PairingState
    from pcremote.config import Config
    from pcremote.server import make_app
    from test_server import FakeBackend

    class Fake:
        public = KEY
        started = []
        challenge = unlock.Unlocker.challenge

        def start(self, challenge, data):
            self.started.append((challenge, data))
            locked[0] = False
            return None

    (tmp_path / "index.html").write_text("x")
    locked, fake, pairing = [True], Fake(), PairingState()
    app = make_app(Config(), FakeBackend(), DeviceStore(tmp_path / "d.json"), pairing, tmp_path,
                   unlocker=fake, is_locked=lambda: locked[0])
    ws = await (await aiohttp_client(app)).ws_connect("/ws")
    await ws.send_json({"t": "pair", "pin": pairing.pin, "name": "phone"})
    assert "unlock" in (await ws.receive_json())["features"]

    await ws.send_json({"t": "unlock", "data": "unasked"})
    assert await ws.receive_json() == {"t": "unlock_done", "ok": False, "why": "invalid"}
    await ws.send_json({"t": "unlock_challenge"})
    c = await ws.receive_json()
    assert c["n"] == KEY["n"] and len(unlock.unb64(c["c"])) == unlock.CHALLENGE
    await ws.send_json({"t": "unlock", "data": "sealed"})
    assert await ws.receive_json() == {"t": "unlock_done", "ok": True}
    assert fake.started == [(unlock.unb64(c["c"]), "sealed")]
    await ws.send_json({"t": "unlock", "data": "sealed"})  # the challenge was used up
    assert (await ws.receive_json())["why"] == "invalid"
