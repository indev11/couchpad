import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Callable


@dataclass
class Device:
    id: str
    name: str
    added: str
    seen: str = ""  # last time this phone connected or disconnected
    tls: bool = False  # paired over HTTPS, so its token never crossed the network in the clear


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _when(v) -> datetime | None:
    try:
        d = datetime.fromisoformat(v)
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _device(r: dict) -> Device:
    return Device(r["id"], r["name"], r["added"], r.get("seen", ""), r.get("tls") is True)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class DeviceStore:
    def __init__(self, path: Path):
        self.path = path
        self._rows: list[dict] = []  # last successfully loaded rows
        self._stamp: tuple | None = None

    def _load(self) -> list[dict]:
        try:
            st = self.path.stat()
            stamp = (st.st_mtime_ns, st.st_size)
            if stamp == self._stamp:  # every mouse move verifies the token: do not re-read an unchanged file
                return list(self._rows)
            rows = json.loads(self.path.read_text(encoding="utf-8"))
            self._rows = [r for r in rows if isinstance(r, dict) and {"id", "name", "added", "hash"} <= r.keys()]
            self._stamp = stamp
        except (FileNotFoundError, ValueError, TypeError):
            self._rows, self._stamp = [], None
        except OSError:  # transient (e.g. mid os.replace): keep serving the last good rows
            pass
        return list(self._rows)

    def _save(self, rows: list[dict]) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)
        self._stamp = None  # two writes can share a timestamp

    def add(self, name: str, tls: bool = False) -> str:
        token = secrets.token_urlsafe(32)
        rows = self._load()
        now = _now().isoformat()
        rows.append({
            "id": secrets.token_hex(4),
            "name": name,
            "added": now,
            "seen": now,
            "tls": tls,
            "hash": _hash(token),
        })
        self._save(rows)
        return token

    def verify(self, token: str | None) -> Device | None:
        if not token or not isinstance(token, str):
            return None
        h = _hash(token)
        found = None
        for r in self._load():  # no early exit: compare every hash
            if hmac.compare_digest(r["hash"], h):
                found = _device(r)
        return found

    def list(self) -> list[Device]:
        return [_device(r) for r in self._load()]

    def touch(self, token: str) -> None:
        """Record that this phone was just here."""
        h = _hash(token)
        rows = self._load()
        for r in rows:
            if r["hash"] == h:
                r["seen"] = _now().isoformat()
                self._save(rows)

    def prune(self, days: int) -> None:
        """Forget phones not seen for `days` days (0 = never). Rows from before this was recorded start counting now."""
        rows = self._load()
        now, changed, kept = _now(), False, []
        for r in rows:
            seen = _when(r.get("seen"))
            if seen is None:
                r["seen"], changed = now.isoformat(), True
            elif days > 0 and now - seen > timedelta(days=days):
                changed = True
                continue
            kept.append(r)
        if changed:
            self._save(kept)
            self._rows = kept

    def revoke(self, id: str) -> bool:
        rows = self._load()
        kept = [r for r in rows if r["id"] != id]
        if len(kept) == len(rows):
            return False
        self._save(kept)
        self._rows = kept  # a transient read error must not resurrect the revoked token
        return True


class PairResult(Enum):
    OK = "ok"
    WRONG = "wrong"
    LOCKED = "locked"
    DISABLED = "disabled"


def _new_pin() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


class PairingState:
    def __init__(self, clock: Callable[[], float] = time.monotonic,
                 max_failures: int = 5, lockout_seconds: float = 60,
                 max_total_failures: int = 30, on_event: Callable[[str], None] | None = None):
        self._clock = clock
        self._max = max_failures
        self._lockout = lockout_seconds
        self._max_total = max_total_failures
        self._on_event = on_event or (lambda kind: None)
        self._total = 0  # process lifetime; never reset
        self._fails = 0
        self._locked_until: float | None = None
        self._pin = _new_pin()

    @property
    def pin(self) -> str:
        self._unlock_if_expired()
        return self._pin

    def _unlock_if_expired(self) -> None:
        if self._locked_until is not None and self._clock() >= self._locked_until:
            self._locked_until = None
            self._fails = 0
            self._pin = _new_pin()

    def rotate(self) -> None:
        """New PIN from the person at the PC (desktop window): also lifts a lockout and re-enables pairing."""
        self._pin = _new_pin()
        self._fails = self._total = 0
        self._locked_until = None

    @property
    def state(self) -> str:
        """"ok", "locked" (60 s after 5 wrong PINs) or "disabled" (after 30 wrong PINs)."""
        if self._total >= self._max_total:
            return "disabled"
        self._unlock_if_expired()
        return "locked" if self._locked_until is not None else "ok"

    def try_pin(self, candidate: str) -> PairResult:
        if self._total >= self._max_total:
            return PairResult.DISABLED
        self._unlock_if_expired()
        if self._locked_until is not None:
            return PairResult.LOCKED
        if isinstance(candidate, str) and hmac.compare_digest(candidate.encode(), self._pin.encode()):
            self._fails = 0
            self._pin = _new_pin()
            return PairResult.OK
        self._fails += 1
        self._total += 1
        if self._total >= self._max_total:
            self._on_event("disabled")
        elif self._fails >= self._max:
            self._locked_until = self._clock() + self._lockout
            self._on_event("locked")
        return PairResult.WRONG
