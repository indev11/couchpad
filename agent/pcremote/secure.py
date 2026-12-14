"""Windows only, opt-in: mouse and keyboard on the secure desktop (UAC prompts and the lock screen).

Only SYSTEM can reach that desktop. A scheduled task starts a small helper as SYSTEM in the signed-in session. The
helper listens on a local named pipe that only administrators and SYSTEM can open, and never on the network. The
admin copy sends it input only while Windows is showing the secure desktop.
"""
import ctypes
import json
import msvcrt
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

from . import admin

TASK = "Couchpad Input"
MARKER = ".secure"  # next to the exe of the admin copy: present = turned on
PIPE = r"\\.\pipe\CouchpadInput"
SDDL = "O:SYD:P(A;;GA;;;SY)(A;;GA;;;BA)"  # owned by SYSTEM; SYSTEM and administrators may open it, nobody else
SYSTEM_SID = "S-1-5-18"
ALLOWED = ("move_by", "button", "wheel", "key", "text", "media", "release_all")
_NO_WINDOW = 0x08000000


def enabled() -> bool:
    return admin.active() and (admin.here() / MARKER).exists()


def note(message: str) -> None:
    """Why input did or did not get through. Never what was typed."""
    if not admin.active():
        return
    try:
        folder = admin.here() / "tmp"
        folder.mkdir(exist_ok=True)
        path = folder / "input.log"
        mode = "a" if not path.exists() or path.stat().st_size < 100_000 else "w"
        with open(path, mode, encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {message}\n")
    except OSError:
        pass


def _kernel():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateNamedPipeW.restype = wintypes.HANDLE
    k.CreateNamedPipeW.argtypes = [wintypes.LPCWSTR] + [wintypes.DWORD] * 6 + [ctypes.c_void_p]
    k.ConnectNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    return k


# ---- the admin copy's side ----------------------------------------------------------------------------------

def owner_of(pipe) -> str | None:
    """The SID that owns the pipe. Only SYSTEM can make SYSTEM the owner, so it cannot be faked."""
    k, a = _kernel(), ctypes.WinDLL("advapi32", use_last_error=True)
    k.LocalFree.argtypes = [ctypes.c_void_p]
    a.GetSecurityInfo.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.DWORD] + [ctypes.c_void_p] * 5
    a.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p)]
    sid, descriptor, text = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_wchar_p()
    # SE_KERNEL_OBJECT, OWNER_SECURITY_INFORMATION
    error = a.GetSecurityInfo(msvcrt.get_osfhandle(pipe.fileno()), 6, 1, ctypes.byref(sid), None, None, None,
                              ctypes.byref(descriptor))
    if error:
        note(f"agent: cannot read the pipe owner, error {error}")
        return None
    try:
        if not a.ConvertSidToStringSidW(sid, ctypes.byref(text)):
            return None
        owner = text.value
        k.LocalFree(text)
        return owner
    finally:
        k.LocalFree(descriptor)


class SecureBackend:
    """The normal backend, except while the secure desktop is up: then input goes to the helper."""
    secure = True

    def __init__(self, backend, is_locked, path: str = PIPE, owner: str = SYSTEM_SID, run=subprocess.Popen,
                 clock=time.monotonic):
        self._backend, self._locked, self._path = backend, is_locked, path
        self._owner, self._run, self._clock = owner, run, clock
        self._pipe, self._asked, self._was = None, float("-inf"), None

    def ready(self) -> bool:
        """Connect to the helper, starting it when needed. Never waits."""
        if self._pipe:
            return True
        try:
            pipe = open(self._path, "wb", buffering=0)
        except OSError as e:
            if self._clock() - self._asked > 2:
                self._asked = self._clock()
                note(f"agent: no helper ({type(e).__name__}), starting it")
                self._run(["schtasks", "/run", "/tn", TASK], creationflags=_NO_WINDOW,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return False
        owner = owner_of(pipe)  # another program must not pose as the helper and read what is typed
        if owner != self._owner:
            note(f"agent: pipe owned by {owner}, not by SYSTEM, refused")
            pipe.close()
            return False
        self._pipe = pipe
        note("agent: connected to the helper")
        return True

    def _send(self, name: str, args: tuple) -> None:
        if self.ready():  # input sent before the helper is up is dropped, as Windows would have
            try:
                self._pipe.write((json.dumps([name, args]) + "\n").encode())
            except OSError:  # helper gone (sign-out, user switch): start a new one next time
                self._pipe.close()
                self._pipe = None

    def watch(self, desktop: str | None, locked: bool) -> None:
        if (desktop, locked) != self._was:
            self._was = desktop, locked
            note(f"agent: input desktop {desktop}, locked {locked}")

    def __getattr__(self, name):
        target = getattr(self._backend, name)
        if name not in ALLOWED:
            return target

        def call(*args):
            if name == "release_all":
                target()
                if self._pipe:
                    self._send(name, ())
            elif self._locked():
                self._send(name, args)
            else:
                target(*args)

        return call


# ---- the helper, running as SYSTEM --------------------------------------------------------------------------

class _Security(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("descriptor", ctypes.c_void_p), ("inherit", wintypes.BOOL)]


def serve(backend, attach=lambda: None, path: str = PIPE, sddl: str = SDDL, up=lambda: None) -> int:
    """One client, then exit. attach() runs before each event, to follow the desktop Windows is showing."""
    k, a = _kernel(), ctypes.WinDLL("advapi32", use_last_error=True)
    sec = _Security(length=ctypes.sizeof(_Security))
    a.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
    descriptor = ctypes.c_void_p()
    admin._check(a.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(descriptor), None))
    sec.descriptor = descriptor
    # inbound, FILE_FLAG_FIRST_PIPE_INSTANCE (no one else may own the name); byte mode, no remote clients
    handle = k.CreateNamedPipeW(path, 0x1 | 0x00080000, 0x8, 1, 0, 65536, 0, ctypes.byref(sec))
    if handle == wintypes.HANDLE(-1).value:
        note(f"helper: no pipe, error {ctypes.get_last_error()}")
        return 1
    up()
    if not k.ConnectNamedPipe(handle, None) and ctypes.get_last_error() != 535:  # already connected
        k.CloseHandle(handle)
        return 1
    note("helper: connected")
    with open(msvcrt.open_osfhandle(handle, 0), "rb") as pipe:
        for line in pipe:
            try:
                name, args = json.loads(line)
                if name in ALLOWED:
                    attach()
                    getattr(backend, name)(*args)
            except Exception as e:  # one bad line must not end the helper
                note(f"helper: {type(e).__name__}")
    backend.release_all()
    return 0


def follow_desktop():
    """Returns a function that moves this thread to the desktop that currently receives input."""
    u = ctypes.WinDLL("user32")
    u.OpenInputDesktop.restype = ctypes.c_void_p
    u.SetThreadDesktop.argtypes = u.CloseDesktop.argtypes = [ctypes.c_void_p]
    held = []

    seen = [None]

    def attach():
        from .power import input_desktop
        name = input_desktop()
        desk = u.OpenInputDesktop(0, False, 0x10000000)  # GENERIC_ALL
        if not desk:
            note("helper: cannot open the input desktop")
            return
        ok = u.SetThreadDesktop(desk)
        if (name, bool(ok)) != seen[0]:
            seen[0] = name, bool(ok)
            note(f"helper: desktop {name}, attached {bool(ok)}")
        if ok:
            held.append(desk)
            while len(held) > 1:
                u.CloseDesktop(held.pop(0))
        else:
            u.CloseDesktop(desk)

    return attach


def check(backend, tries: int = 20, sleep=time.sleep) -> int:
    """Run from the admin copy: start the helper the way a locked PC would, and say whether input reaches it."""
    probe = SecureBackend(backend, lambda: True)
    for _ in range(tries):
        if probe.ready():
            probe.move_by(0, 0)
            note("check: ok")
            return 0
        sleep(0.5)
    note("check: failed")
    return 1


def main(here: bool, test: bool = False) -> int:
    if not enabled():
        return 1
    if test:
        from .backends.winput import WinputBackend
        return check(WinputBackend())
    note(f"helper: {'started' if here else 'task run'}")
    if not here:
        from .unlock import spawn_in_session
        try:
            return spawn_in_session(["input", "--here"])
        except OSError as e:
            note(f"helper: could not start in the session: {e}")
            return 1
    from .backends.winput import WinputBackend
    return serve(WinputBackend(), follow_desktop())


def setup(on: bool, run=subprocess.run) -> None:
    exe = Path(sys.executable)
    marker = exe.parent / MARKER
    if on:
        from .unlock import task_script
        marker.write_text("1", encoding="utf-8")
        admin._ps(task_script(exe, TASK, "input"), run)
    else:
        admin._ps(f"Unregister-ScheduledTask -TaskName {admin._q(TASK)} -Confirm:$false -ErrorAction SilentlyContinue",
                  run)
        marker.unlink(missing_ok=True)
