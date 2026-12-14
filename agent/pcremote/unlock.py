"""Windows only, opt-in: unlock this PC from the phone app. Needs admin mode.

The phone encrypts the password to an RSA key that Windows keeps for administrators and SYSTEM. The admin copy only
passes the encrypted bytes on: it writes them next to itself (where only administrators can write) and starts a
one-off scheduled task that runs as SYSTEM, which decrypts and types them on the lock screen and exits.
Nothing running as SYSTEM listens to the network.
"""
import base64
import ctypes
import hashlib
import json
import secrets
import struct
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

from . import admin

TASK = "Couchpad Unlock"
KEY_NAME = "CouchpadUnlock"
MARKER = ".unlock"    # public key, next to the exe of the admin copy: present = turned on
REQUEST = ".unlock-request"
CHALLENGE = 16        # bytes the phone must return inside the encryption, so a recording is useless
LIFETIME = 30.0       # seconds a request stays usable
_PROVIDER = "Microsoft Software Key Storage Provider"
_MACHINE, _OVERWRITE, _OAEP = 0x20, 0x80, 4


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


# ---- the key (Windows CNG) ----------------------------------------------------------------------------------

class _Oaep(ctypes.Structure):
    _fields_ = [("alg", wintypes.LPCWSTR), ("label", ctypes.c_void_p), ("label_size", wintypes.ULONG)]


class Key:
    def __init__(self, name: str = KEY_NAME, machine: bool = True):
        self.name, self.flags = name, _MACHINE if machine else 0
        n = self.n = ctypes.WinDLL("ncrypt")
        handle, ptr, dword = ctypes.c_size_t, ctypes.c_void_p, wintypes.DWORD
        out = ctypes.POINTER(handle)
        size = ctypes.POINTER(dword)
        n.NCryptOpenStorageProvider.argtypes = [out, wintypes.LPCWSTR, dword]
        n.NCryptCreatePersistedKey.argtypes = [handle, out, wintypes.LPCWSTR, wintypes.LPCWSTR, dword, dword]
        n.NCryptOpenKey.argtypes = [handle, out, wintypes.LPCWSTR, dword, dword]
        n.NCryptSetProperty.argtypes = [handle, wintypes.LPCWSTR, ptr, dword, dword]
        n.NCryptFinalizeKey.argtypes = [handle, dword]
        n.NCryptExportKey.argtypes = [handle, handle, wintypes.LPCWSTR, ptr, ptr, dword, size, dword]
        n.NCryptDecrypt.argtypes = [handle, ptr, dword, ptr, ptr, dword, size, dword]
        n.NCryptDeleteKey.argtypes = [handle, dword]
        n.NCryptFreeObject.argtypes = [handle]

    def _call(self, name, *args):
        status = getattr(self.n, name)(*args)
        if status:
            raise OSError(f"{name} failed: 0x{status & 0xFFFFFFFF:08x}")

    def _provider(self):
        provider = ctypes.c_size_t()
        self._call("NCryptOpenStorageProvider", ctypes.byref(provider), _PROVIDER, 0)
        return provider

    def _open(self):
        provider, key = self._provider(), ctypes.c_size_t()
        try:
            self._call("NCryptOpenKey", provider, ctypes.byref(key), self.name, 0, self.flags)
        finally:
            self.n.NCryptFreeObject(provider)
        return key

    def create(self) -> None:
        provider, key, bits = self._provider(), ctypes.c_size_t(), wintypes.DWORD(2048)
        try:
            self._call("NCryptCreatePersistedKey", provider, ctypes.byref(key), "RSA", self.name, 0,
                       self.flags | _OVERWRITE)
            self._call("NCryptSetProperty", key, "Length", ctypes.byref(bits), 4, 0)
            self._call("NCryptFinalizeKey", key, 0)
        finally:
            self.n.NCryptFreeObject(provider)
            if key:
                self.n.NCryptFreeObject(key)

    def public(self) -> dict:
        """{"n": ..., "e": ...} in base64url, as WebCrypto wants it."""
        key, size = self._open(), wintypes.DWORD()
        try:
            self._call("NCryptExportKey", key, 0, "RSAPUBLICBLOB", None, None, 0, ctypes.byref(size), 0)
            blob = ctypes.create_string_buffer(size.value)
            self._call("NCryptExportKey", key, 0, "RSAPUBLICBLOB", None, blob, size, ctypes.byref(size), 0)
        finally:
            self.n.NCryptFreeObject(key)
        _magic, _bits, e_len, n_len, _p, _q = struct.unpack_from("<6I", blob.raw)
        return {"n": b64(blob.raw[24 + e_len:24 + e_len + n_len]), "e": b64(blob.raw[24:24 + e_len])}

    def decrypt(self, data: bytes) -> bytes:
        key, size = self._open(), wintypes.DWORD()
        out = ctypes.create_string_buffer(512)
        try:
            padding = _Oaep("SHA256", None, 0)
            self._call("NCryptDecrypt", key, data, len(data), ctypes.byref(padding), out, len(out),
                       ctypes.byref(size), _OAEP)
            return out.raw[:size.value]
        finally:
            ctypes.memset(out, 0, len(out))
            self.n.NCryptFreeObject(key)

    def delete(self) -> None:
        try:
            self._call("NCryptDeleteKey", self._open(), 0)
        except OSError:
            pass  # never created


def fingerprint(public: dict) -> str:
    """Goes into the QR code; the app only encrypts to a key that matches it."""
    return b64(hashlib.sha256(f"{public['n']}.{public['e']}".encode()).digest())


def public_key(folder: Path | None = None) -> dict | None:
    """The public key when unlocking is turned on, else None."""
    try:
        key = json.loads(((folder or admin.here()) / MARKER).read_text(encoding="utf-8"))
        return {"n": str(key["n"]), "e": str(key["e"])}
    except (OSError, ValueError, KeyError, TypeError):
        return None


# ---- the admin copy's side ----------------------------------------------------------------------------------

class Unlocker:
    """One challenge at a time, a few tries, then hand over to the SYSTEM task."""

    def __init__(self, folder: Path, public: dict, run=subprocess.run, clock=time.monotonic,
                 tries: int = 5, window: float = 300.0):
        self.folder, self.public = folder, public
        self._run, self._clock, self._tries, self._window = run, clock, tries, window
        self._used: list[float] = []

    def challenge(self) -> bytes:
        return secrets.token_bytes(CHALLENGE)

    def start(self, challenge: bytes, data: str) -> str | None:
        """Returns why it did not start, or None."""
        now = self._clock()
        self._used = [t for t in self._used if now - t < self._window]
        if len(self._used) >= self._tries:
            return "wait"
        try:
            if len(unb64(data)) != 256:
                return "invalid"
        except (ValueError, TypeError):
            return "invalid"
        self._used.append(now)
        (self.folder / REQUEST).write_text(
            json.dumps({"challenge": b64(challenge), "data": data, "at": time.time()}), encoding="utf-8")
        done = self._run(["schtasks", "/run", "/tn", TASK], capture_output=True, creationflags=0x08000000)
        return None if done.returncode == 0 else "failed"


# ---- setting it up (installer, elevated) -------------------------------------------------------------------

def task_script(exe: Path, name: str = TASK, argument: str = "unlock") -> str:
    q = admin._q
    return (
        f"$a = New-ScheduledTaskAction -Execute {q(exe)} -Argument {q(argument)} -WorkingDirectory {q(exe.parent)}; "
        "$p = New-ScheduledTaskPrincipal -UserId 'S-1-5-18' -LogonType ServiceAccount -RunLevel Highest; "
        "$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries "
        "-ExecutionTimeLimit (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -Priority 4; "
        f"Register-ScheduledTask -TaskName {q(name)} -Action $a -Principal $p -Settings $s -Force | Out-Null")


def setup(on: bool, run=subprocess.run, key=None) -> None:
    exe = Path(sys.executable)
    key = key or Key()
    marker = exe.parent / MARKER
    if on:
        try:
            public = key.public()  # an update keeps the key, so phones stay set up
        except OSError:
            key.create()
            public = key.public()
        marker.write_text(json.dumps(public), encoding="utf-8")
        admin._ps(task_script(exe), run)
    else:
        admin._ps(f"Unregister-ScheduledTask -TaskName {admin._q(TASK)} -Confirm:$false -ErrorAction SilentlyContinue",
                  run)
        marker.unlink(missing_ok=True)
        key.delete()


# ---- the SYSTEM task ---------------------------------------------------------------------------------------

class _SessionInfo(ctypes.Structure):  # the head of WTSINFOEXW
    _fields_ = [("level", wintypes.DWORD), ("pad", wintypes.DWORD), ("session", wintypes.ULONG),
                ("state", ctypes.c_int), ("flags", ctypes.c_long)]


def session_locked(session: int) -> bool:
    """Locked means the lock screen, not an administrator prompt. False when we cannot tell."""
    w = ctypes.WinDLL("wtsapi32")
    buf, size = ctypes.c_void_p(), wintypes.DWORD()
    w.WTSQuerySessionInformationW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_int,
                                              ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.DWORD)]
    w.WTSFreeMemory.argtypes = [ctypes.c_void_p]
    if not w.WTSQuerySessionInformationW(None, session, 25, ctypes.byref(buf), ctypes.byref(size)):  # SessionInfoEx
        return False
    try:
        info = ctypes.cast(buf, ctypes.POINTER(_SessionInfo)).contents
        return info.level == 1 and info.flags == 0  # WTS_SESSIONSTATE_LOCK
    finally:
        w.WTSFreeMemory(buf)


def password_from(request: str, decrypt, now: float) -> str | None:
    """The password in a request, or None if it is stale, replayed or damaged."""
    try:
        r = json.loads(request)
        if not 0 <= now - float(r["at"]) <= LIFETIME:
            return None
        plain = decrypt(unb64(r["data"]))
        if not secrets.compare_digest(plain[:CHALLENGE], unb64(r["challenge"])):
            return None
        text = plain[CHALLENGE:].decode("utf-8")
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return text if text and text.isprintable() else None


def type_password(backend, password: str, sleep=time.sleep) -> None:
    backend.key("backspace", [])  # any key lifts the lock screen curtain; this one types nothing
    sleep(1.2)
    backend.key("a", ["ctrl"])    # whatever was half typed is replaced
    backend.key("backspace", [])
    backend.text(password)
    sleep(0.1)
    backend.key("enter", [])


def type_here(folder: Path) -> int:
    """Runs as SYSTEM on the lock screen's desktop."""
    k = ctypes.WinDLL("kernel32")
    session = wintypes.DWORD()
    k.ProcessIdToSessionId(k.GetCurrentProcessId(), ctypes.byref(session))
    path = folder / REQUEST
    try:
        request = path.read_text(encoding="utf-8")
        path.unlink()  # once only
    except OSError:
        return 1
    if not session_locked(session.value):
        return 2
    password = password_from(request, Key().decrypt, time.time())
    if password is None:
        return 3
    from .backends.winput import WinputBackend
    type_password(WinputBackend(), password)
    return 0


def spawn_in_session(args: list[str]) -> int:
    """Scheduled tasks run as SYSTEM in session 0, which has no screen: start a copy on the lock screen."""
    k, a = (ctypes.WinDLL(n, use_last_error=True) for n in ("kernel32", "advapi32"))
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    a.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    a.DuplicateTokenEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                   ctypes.POINTER(wintypes.HANDLE)]
    a.SetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    a.CreateProcessAsUserW.argtypes = [
        wintypes.HANDLE, wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.BOOL,
        wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(admin._StartupInfo),
        ctypes.POINTER(admin._ProcessInfo)]
    session = wintypes.DWORD(k.WTSGetActiveConsoleSessionId())
    token, copy = wintypes.HANDLE(), wintypes.HANDLE()
    admin._check(a.OpenProcessToken(k.GetCurrentProcess(), 0xF01FF, ctypes.byref(token)))
    admin._check(a.DuplicateTokenEx(token, 0x02000000, None, 2, 1, ctypes.byref(copy)))
    admin._check(a.SetTokenInformation(copy, 12, ctypes.byref(session), 4))  # TokenSessionId
    start = admin._StartupInfo(cb=ctypes.sizeof(admin._StartupInfo), desktop="winsta0\\Winlogon")
    info = admin._ProcessInfo()
    line = ctypes.create_unicode_buffer(subprocess.list2cmdline([sys.executable, *args]))
    admin._check(a.CreateProcessAsUserW(copy, None, line, None, None, False, 0x08000000, None,
                                        str(admin.here()), ctypes.byref(start), ctypes.byref(info)))
    for handle in (info.thread, info.process, copy, token):
        k.CloseHandle(handle)
    return 0


def main(here: bool) -> int:
    if not admin.active():  # only the installed admin copy, run by an administrator or SYSTEM
        return 1
    return type_here(admin.here()) if here else spawn_in_session(["unlock", "--here"])
