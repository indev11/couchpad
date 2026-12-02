import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Callable


@dataclass
class Device:
    id: str
    name: str
    added: str


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class DeviceStore:
    def __init__(self, path: Path):
        self.path = path

    def _load(self) -> list[dict]:
        try:
            rows = json.loads(self.path.read_text(encoding="utf-8"))
            return [r for r in rows if isinstance(r, dict) and {"id", "name", "added", "hash"} <= r.keys()]
        except (OSError, ValueError, TypeError):
            return []

    def _save(self, rows: list[dict]) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def add(self, name: str) -> str:
        token = secrets.token_urlsafe(32)
        rows = self._load()
        rows.append({
            "id": secrets.token_hex(4),
            "name": name,
            "added": datetime.now(timezone.utc).isoformat(),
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
                found = Device(r["id"], r["name"], r["added"])
        return found

    def list(self) -> list[Device]:
        return [Device(r["id"], r["name"], r["added"]) for r in self._load()]

    def revoke(self, id: str) -> bool:
        rows = self._load()
        kept = [r for r in rows if r["id"] != id]
        if len(kept) == len(rows):
            return False
        self._save(kept)
        return True


class PairResult(Enum):
    OK = "ok"
    WRONG = "wrong"
    LOCKED = "locked"


def _new_pin() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


class PairingState:
    def __init__(self, clock: Callable[[], float] = time.monotonic,
                 max_failures: int = 5, lockout_seconds: float = 60):
        self._clock = clock
        self._max = max_failures
        self._lockout = lockout_seconds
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

    def try_pin(self, candidate: str) -> PairResult:
        self._unlock_if_expired()
        if self._locked_until is not None:
            return PairResult.LOCKED
        if isinstance(candidate, str) and hmac.compare_digest(candidate.encode(), self._pin.encode()):
            self._fails = 0
            self._pin = _new_pin()
            return PairResult.OK
        self._fails += 1
        if self._fails >= self._max:
            self._locked_until = self._clock() + self._lockout
        return PairResult.WRONG
