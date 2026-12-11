import subprocess
import sys
import time

import pytest

from pcremote import launcher as L
from pcremote.launcher import AppNotFound, Launcher


@pytest.fixture
def started(monkeypatch):
    calls = []
    monkeypatch.setattr(L.os, "startfile", lambda p: calls.append(str(p)), raising=False)
    monkeypatch.setattr(L, "_open", lambda p: calls.append(str(p)))
    return calls


def make_root(tmp_path):
    root = tmp_path / "Programs"
    (root / "Sub").mkdir(parents=True)
    for p in ("Zed.lnk", "alpha.lnk", "Sub/Beta.lnk", "notes.txt"):
        (root / p).write_text("x")
    return root


def test_list_apps_scans_lnk_sorted_ids_stable(tmp_path):
    ln = Launcher([make_root(tmp_path), tmp_path / "missing"])
    apps = ln.list_apps()
    assert [a["name"] for a in apps] == ["alpha", "Beta", "Zed"]
    assert all(set(a) == {"id", "name"} and len(a["id"]) == 12 for a in apps)
    assert apps == ln.list_apps()


def test_open_app_resolves_id_and_unknown_raises(tmp_path, started):
    ln = Launcher([make_root(tmp_path)])
    app = ln.list_apps()[0]
    ln.open_app(app["id"])
    assert started and started[0].endswith("alpha.lnk")
    with pytest.raises(AppNotFound):
        ln.open_app("../../evil")
    assert len(started) == 1


def test_open_url_rejects_non_http(started):
    ln = Launcher([])
    ln.open_url("https://example.com/a")
    for bad in ("file:///c:/x", "calc.exe", "javascript:1", "ftp://x"):
        with pytest.raises(ValueError):
            ln.open_url(bad)
    assert started == ["https://example.com/a"]


class FakeProc:
    pid = 1

    def __init__(self, rc=0):
        self.rc = rc

    def wait(self, timeout=None):
        return self.rc


def test_run_builds_script_command_and_uses_no_shell(monkeypatch):
    seen = {}

    def popen(args, **kw):
        seen["args"], seen["kw"] = args, kw
        return FakeProc(3)

    monkeypatch.setattr(L.subprocess, "Popen", popen)
    assert Launcher([]).run(None, "C:/s.ps1", "C:/w", 5) == (3, None)
    a = seen["args"]
    assert isinstance(a, list) and a[0].lower().startswith("powershell")
    assert a[1:] == ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", "C:/s.ps1"]
    assert not seen["kw"].get("shell")
    assert seen["kw"]["cwd"] == "C:/w"
    assert seen["kw"]["stdin"] == seen["kw"]["stdout"] == subprocess.DEVNULL


def test_run_cannot_start_hides_details(monkeypatch):
    def popen(*a, **k):
        raise OSError(2, "nope", "C:/secret/x.exe")

    monkeypatch.setattr(L.subprocess, "Popen", popen)
    assert Launcher([]).run(["C:/secret/x.exe"], None, None, 5) == (None, "cannot start")


def test_run_timeout_kills_process(monkeypatch):
    procs, real = [], subprocess.Popen
    monkeypatch.setattr(L.subprocess, "Popen", lambda *a, **k: procs.append(real(*a, **k)) or procs[-1])
    t = time.monotonic()
    code, err = Launcher([]).run([sys.executable, "-c", "import time; time.sleep(5)"], None, None, 0.5)
    assert (code, err) == (None, "timeout")
    assert time.monotonic() - t < 3
    assert procs[0].wait(timeout=2) is not None  # process is dead


def test_open_url_rejects_missing_netloc(started):
    for u in ("http:calc.exe", "https:///x", "file:///c:/x"):
        with pytest.raises(ValueError):
            Launcher([]).open_url(u)
    assert not started


def test_open_app_deleted_shortcut_is_app_not_found(tmp_path, monkeypatch):
    def boom(p):
        raise FileNotFoundError(p)
    monkeypatch.setattr(L.os, "startfile", boom, raising=False)
    ln = Launcher([make_root(tmp_path)])
    with pytest.raises(AppNotFound):
        ln.open_app(ln.list_apps()[0]["id"])


@pytest.mark.parametrize("u", [" https://x", "ht\ttps://x", "https://x y", "https://x\r\n"])
def test_open_url_rejects_whitespace_and_controls(started, u):
    with pytest.raises(ValueError):
        Launcher([]).open_url(u)
    assert not started


@pytest.mark.skipif(sys.platform != "win32", reason="Windows creation flags")
def test_taskkill_has_no_window(monkeypatch):
    seen = {}
    monkeypatch.setattr(L.sys, "platform", "win32")
    monkeypatch.setattr(L.subprocess, "run", lambda *a, **k: seen.update(k))
    class P:
        pid = 1
        def kill(self): pass
        def wait(self): pass
    L._kill_tree(P())
    assert seen.get("creationflags") == getattr(L.subprocess, "CREATE_NO_WINDOW", 0) != 0


def test_store_apps_are_listed_next_to_shortcuts(tmp_path):
    ln = Launcher([make_root(tmp_path)], store_apps=lambda: [("Zz Store App", "shell:AppsFolder\\x_1!App")])
    assert ln.list_apps()[-1]["name"] == "Zz Store App"
