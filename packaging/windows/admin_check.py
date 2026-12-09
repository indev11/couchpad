"""Check the Windows behaviour that admin mode relies on. Run it as administrator (it asks nothing else):

    Start-Process -Verb RunAs python -ArgumentList <full path to this file>

It registers a temporary scheduled task and removes it again, opens Task Manager (only if it is not open already)
and closes it with Couchpad's own keyboard input. Installs nothing, changes no setting.
"""
import ctypes
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "agent"))

from pcremote import admin  # noqa: E402
from pcremote.backends import make_backend  # noqa: E402
from pcremote.winctl import Desk  # noqa: E402

TASK = "Couchpad-check"


def report(ok: bool, what: str) -> None:
    print(("PASS  " if ok else "FAIL  ") + what, flush=True)


def says_elevated(out: Path, seconds: float = 15) -> str | None:
    end = time.time() + seconds
    while time.time() < end:
        if out.exists() and (text := out.read_text()):
            return text
        time.sleep(0.3)
    return None


def task_manager():
    return next((w for w in Desk().windows() if w["app"].lower() == "taskmgr"), None)


def main() -> None:
    if not admin.elevated():
        print("Run this as administrator.")
        return
    work = Path(tempfile.mkdtemp(prefix="couchpad-check-"))
    me, quiet = Path(__file__).resolve(), 0x08000000

    child = admin.Popen([sys.executable, me, "who", work / "child"], creationflags=quiet)
    child.wait(30)
    report(says_elevated(work / "child") == "0", "what Couchpad starts does NOT get administrator rights")

    admin._ps(admin.task_script(Path(sys.executable), TASK, subprocess.list2cmdline([str(me), "who", str(work / "task")])))
    try:
        # started the way the ordinary Couchpad does it: without administrator rights, and no permission prompt
        admin.Popen(["schtasks", "/run", "/tn", TASK], creationflags=quiet).wait(30)
        report(says_elevated(work / "task") == "1", "an ordinary program can start the task, and it runs as administrator")
    finally:
        admin._ps(f"Unregister-ScheduledTask -TaskName '{TASK}' -Confirm:$false")

    if task_manager():
        print("SKIP  Task Manager is already open: close it and run again to check input.")
        return
    subprocess.Popen(["taskmgr"], shell=True)
    for _ in range(40):
        time.sleep(0.25)
        if window := task_manager():
            break
    else:
        report(False, "Task Manager did not open")
        return
    Desk().focus(window["id"])
    time.sleep(1)
    make_backend("f").key("f4", ["alt"])
    time.sleep(1.5)
    report(task_manager() is None, "keyboard input reaches Task Manager (it closed)")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "who":
        Path(sys.argv[2]).write_text(str(int(bool(ctypes.windll.shell32.IsUserAnAdmin()))))
    else:
        try:
            main()
        except Exception as e:
            report(False, f"{type(e).__name__}: {e}")
        input("Press Enter to close.")
