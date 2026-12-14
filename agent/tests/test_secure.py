import json
import sys
import threading

import pytest

pytest.importorskip("msvcrt")  # the helper is Windows only
from pcremote import admin, secure  # noqa: E402

windows = pytest.mark.skipif(sys.platform != "win32", reason="Windows named pipes")


class Recorder:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *a: self.calls.append((name, list(a)))


def test_input_goes_to_the_helper_only_while_the_secure_desktop_is_up():
    plain, sent, locked = Recorder(), [], [False]
    b = secure.SecureBackend(plain, lambda: locked[0])
    b._pipe = type("P", (), {"write": lambda self, d: sent.append(json.loads(d))})()
    b.move_by(1, 2)
    locked[0] = True
    b.key("enter", [])
    assert plain.calls == [("move_by", [1, 2])] and sent == [["key", ["enter", []]]]
    b.release_all()  # both sides let go
    assert plain.calls[-1] == ("release_all", []) and sent[-1] == ["release_all", []]


def test_missing_helper_is_started_once_and_input_is_dropped(tmp_path):
    plain, runs = Recorder(), []
    b = secure.SecureBackend(plain, lambda: True, path=str(tmp_path / "no" / "pipe"), run=lambda a, **k: runs.append(a),
                             clock=lambda: 100.0)
    b.text("x")
    b.text("y")
    assert runs == [["schtasks", "/run", "/tn", secure.TASK]] and plain.calls == []


def serve(path, sddl):
    helper, up = Recorder(), threading.Event()
    t = threading.Thread(target=secure.serve, args=(helper,), kwargs={"path": path, "sddl": sddl, "up": up.set},
                         daemon=True)
    t.start()
    assert up.wait(5)
    return helper, t


@windows
def test_the_pipe_carries_only_allowed_calls():
    path = r"\\.\pipe\CouchpadTest-ok"
    helper, t = serve(path, "D:P(A;;GA;;;WD)")  # open to the test; the real one is SDDL
    pipe = open(path, "wb", buffering=0)
    pipe.write(b'["key", ["enter", []]]\n["__class__", []]\nnot json\n')
    pipe.close()
    t.join(5)
    assert helper.calls == [("key", ["enter", []]), ("release_all", [])]


@windows
@pytest.mark.skipif(admin.elevated(), reason="needs an ordinary (not elevated) process")
def test_a_pipe_not_owned_by_system_is_refused():
    path = r"\\.\pipe\CouchpadTest-owner"
    serve(path, "D:P(A;;GA;;;WD)")
    with open(path, "wb", buffering=0) as pipe:
        owner = secure.owner_of(pipe)
    assert owner and owner != secure.SYSTEM_SID

    serve(path + "2", "D:P(A;;GA;;;WD)")
    assert secure.SecureBackend(Recorder(), lambda: True, path=path + "2").ready() is False
    serve(path + "3", "D:P(A;;GA;;;WD)")
    assert secure.SecureBackend(Recorder(), lambda: True, path=path + "3", owner=owner).ready() is True


@windows
@pytest.mark.skipif(admin.elevated(), reason="needs an ordinary (not elevated) process")
def test_an_ordinary_program_cannot_open_or_pose_as_the_real_pipe():
    path = r"\\.\pipe\CouchpadTest-locked"
    serve(path, "D:P(A;;GA;;;SY)(A;;GA;;;BA)")
    with pytest.raises(PermissionError):
        open(path, "wb", buffering=0)
    assert secure.serve(Recorder(), path=path + "-owned") == 1  # only SYSTEM can create one SYSTEM owns


async def test_a_ping_is_answered_and_says_input_gets_through_when_locked(aiohttp_client, tmp_path):
    from pcremote import server
    from pcremote.auth import DeviceStore, PairingState
    from pcremote.config import Config

    (tmp_path / "index.html").write_text("x")
    pairing = PairingState()
    backend = secure.SecureBackend(Recorder(), lambda: True, path=str(tmp_path / "no" / "pipe"), run=lambda *a, **k: None)
    app = server.make_app(Config(), backend, DeviceStore(tmp_path / "d.json"), pairing, tmp_path,
                          is_locked=lambda: True, keep_awake=lambda on: None)
    ws = await (await aiohttp_client(app)).ws_connect("/ws")
    await ws.send_json({"t": "pair", "pin": pairing.pin, "name": "p"})
    assert (await ws.receive_json())["t"] == "ok"
    await ws.send_json({"t": "ping"})
    assert await ws.receive_json(timeout=3) == {"t": "pong", "locked": True, "input": True}
