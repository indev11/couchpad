"""Windows only, opt-in "admin mode".

The installer puts a second copy in Program Files, where only administrators can write, and registers a scheduled
task that runs it with administrator rights without asking again. That copy can control administrator windows.
Because it has those rights, it must not hand them to anything else:
  - every program, link and file it opens is started with the rights of the ordinary desktop (Popen, open_target);
  - it takes no environment settings from the user that could load code into it or its helpers (scrub);
  - programs on this computer cannot connect as a phone (is_this_computer);
  - macros may not type into administrator windows (see MacroRunner).
"""
import ctypes
import os
import socket
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

TASK = "Couchpad"
MARKER = ".admin"  # next to the exe of the admin copy
_NO_WINDOW = 0x08000000


def elevated() -> bool:
    return sys.platform == "win32" and bool(ctypes.windll.shell32.IsUserAnAdmin())


def here() -> Path:
    return Path(sys.executable).parent


def active() -> bool:
    """This process is the admin copy, running with its rights."""
    return bool(getattr(sys, "frozen", False)) and elevated() and (here() / MARKER).exists()


def system_root() -> str:
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.kernel32.GetSystemWindowsDirectoryW(buf, 260)
    return buf.value


def installed() -> bool:
    """An admin copy exists on this PC."""
    if sys.platform != "win32":
        return False
    base = os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles", "")
    return bool(base) and (Path(base) / "Couchpad Admin" / MARKER).exists()


def scrub(env=os.environ, root: str | None = None, temp: Path | None = None) -> None:
    """Drop user-settable variables that make Windows, .NET or PowerShell load code of the user's choosing."""
    root = root or system_root()
    for name in list(env):
        if name.upper().startswith(("COR_", "CORECLR_", "COMPLUS_", "DOTNET_")):
            del env[name]
    system32 = root + "\\System32"
    env["SystemRoot"] = env["windir"] = root
    env["PATH"] = ";".join([system32, root, system32 + "\\WindowsPowerShell\\v1.0"])
    env["PSModulePath"] = system32 + "\\WindowsPowerShell\\v1.0\\Modules"
    if temp is not None:
        temp.mkdir(parents=True, exist_ok=True)
        env["TEMP"] = env["TMP"] = str(temp)


def is_this_computer(ip: str) -> bool:
    """True when ip is one of this computer's own addresses: only those can be bound to."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind((ip.removeprefix("::ffff:"), 0))
        return True
    except OSError:
        return False


# ---- starting things without our rights -----------------------------------------------------------------------

class _StartupInfo(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD)] + [(n, wintypes.LPWSTR) for n in ("reserved", "desktop", "title")] + [
        (n, wintypes.DWORD) for n in ("x", "y", "w", "h", "cx", "cy", "fill", "flags")] + [
        ("show", wintypes.WORD), ("reserved2", wintypes.WORD), ("reserved3", ctypes.c_void_p)] + [
        (n, wintypes.HANDLE) for n in ("stdin", "stdout", "stderr")]


class _ProcessInfo(ctypes.Structure):
    _fields_ = [("process", wintypes.HANDLE), ("thread", wintypes.HANDLE), ("pid", wintypes.DWORD),
                ("tid", wintypes.DWORD)]


def _check(ok):
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())


def _desktop_token(k, a, u):
    """A copy of the token of the Windows shell: the signed-in user without administrator rights."""
    u.GetShellWindow.restype = wintypes.HWND
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    k.OpenProcess.restype = wintypes.HANDLE
    a.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    a.DuplicateTokenEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                   ctypes.POINTER(wintypes.HANDLE)]
    pid = wintypes.DWORD()
    u.GetWindowThreadProcessId(u.GetShellWindow(), ctypes.byref(pid))
    if not pid.value:
        raise OSError("no desktop shell to start programs with")
    process = k.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    _check(process)
    token, copy = wintypes.HANDLE(), wintypes.HANDLE()
    try:
        _check(a.OpenProcessToken(process, 0x0002, ctypes.byref(token)))  # TOKEN_DUPLICATE
        # MAXIMUM_ALLOWED, SecurityImpersonation, TokenPrimary
        _check(a.DuplicateTokenEx(token, 0x02000000, None, 2, 1, ctypes.byref(copy)))
        return copy
    finally:
        if token:
            k.CloseHandle(token)
        k.CloseHandle(process)


class Popen:
    """The part of subprocess.Popen that Couchpad uses, but with the desktop's rights instead of ours."""

    def __init__(self, argv, cwd=None, creationflags=0, **_ignored):
        k, a, u = (ctypes.WinDLL(n, use_last_error=True) for n in ("kernel32", "advapi32", "user32"))
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        k.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        a.CreateProcessWithTokenW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD, ctypes.c_void_p,
            wintypes.LPCWSTR, ctypes.POINTER(_StartupInfo), ctypes.POINTER(_ProcessInfo)]
        self._k, self.returncode = k, None
        token = _desktop_token(k, a, u)
        start, info = _StartupInfo(cb=ctypes.sizeof(_StartupInfo)), _ProcessInfo()
        line = ctypes.create_unicode_buffer(subprocess.list2cmdline([str(x) for x in argv]))
        try:  # no environment given: Windows builds the user's own, not our scrubbed one
            _check(a.CreateProcessWithTokenW(token, 0, None, line, creationflags & _NO_WINDOW, None,
                                             str(cwd) if cwd else None, ctypes.byref(start), ctypes.byref(info)))
        finally:
            k.CloseHandle(token)
        k.CloseHandle(info.thread)
        self._handle, self.pid = info.process, info.pid

    def wait(self, timeout=None):
        ms = 0xFFFFFFFF if timeout is None else int(timeout * 1000)
        if self._k.WaitForSingleObject(self._handle, ms) != 0:
            raise subprocess.TimeoutExpired("process", timeout)
        code = wintypes.DWORD()
        self._k.GetExitCodeProcess(self._handle, ctypes.byref(code))
        self.returncode = code.value
        return code.value

    def kill(self):
        self._k.TerminateProcess(self._handle, 1)


def popen(argv, **kw):
    return (Popen if active() else subprocess.Popen)(argv, **kw)


def open_target(target) -> None:
    """Open a link, shortcut or file with its usual program, never with our rights."""
    if active():  # Windows has no "start this document as someone else": a plain copy of us does the opening
        Popen([sys.executable, "shell-open", str(target)])
    else:
        os.startfile(target)  # noqa: S606


# ---- setting it up (run by the installer, with administrator rights) ------------------------------------------

def _ps(script: str, run=subprocess.run) -> None:
    run(["powershell", "-NoProfile", "-NonInteractive", "-Command", "$ErrorActionPreference='Stop'; " + script],
        check=True, capture_output=True, creationflags=_NO_WINDOW)


def _q(s) -> str:
    return "'" + str(s).replace("'", "''") + "'"


def task_script(exe: Path, name: str = TASK, arguments: str = "--background") -> str:
    """Priority 4 is normal priority; scheduled tasks otherwise run below it, which makes the pointer lag."""
    return (
        f"$a = New-ScheduledTaskAction -Execute {_q(exe)} -Argument {_q(arguments)} -WorkingDirectory {_q(exe.parent)}; "
        "$p = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) "
        "-LogonType Interactive -RunLevel Highest; "
        "$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries "
        "-ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -Priority 4; "
        f"Register-ScheduledTask -TaskName {_q(name)} -Action $a -Principal $p -Settings $s -Force | Out-Null")


def firewall_args(exe: Path) -> list[str]:
    return ["netsh", "advfirewall", "firewall", "add", "rule", "name=Couchpad Admin", "dir=in", "action=allow",
            f"program={exe}", "profile=private", "enable=yes"]


def setup(on: bool, run=subprocess.run) -> None:
    exe = Path(sys.executable)
    quiet = {"capture_output": True, "creationflags": _NO_WINDOW}
    run(["netsh", "advfirewall", "firewall", "delete", "rule", "name=Couchpad Admin"], **quiet)
    # stop any Couchpad still running (not this one), so the new copy can take the port
    run(["taskkill", "/F", "/IM", "Couchpad.exe", "/FI", f"PID ne {os.getpid()}"], **quiet)
    if on:
        (exe.parent / MARKER).write_text("1", encoding="utf-8")
        _ps(task_script(exe), run)
        run(firewall_args(exe), check=True, **quiet)
    else:
        _ps(f"Unregister-ScheduledTask -TaskName {_q(TASK)} -Confirm:$false -ErrorAction SilentlyContinue", run)
        (exe.parent / MARKER).unlink(missing_ok=True)


def start_task(run=subprocess.run) -> bool:
    try:
        return run(["schtasks", "/run", "/tn", TASK], capture_output=True, creationflags=_NO_WINDOW).returncode == 0
    except OSError:
        return False
