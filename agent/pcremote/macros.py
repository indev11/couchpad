import copy
import hashlib
import json
import os
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

from .launcher import url_ok
from .protocol import KEY_NAMES, MEDIA, MODS

MAX_PAGES, MAX_BUTTONS, MAX_STEPS, MAX_LABEL, MAX_TEXT = 8, 256, 12, 24, 300
MAX_WAIT, MAX_WAIT_TOTAL, MAX_ARGV = 2000, 5000, 32
COLORS = frozenset("accent red green blue amber violet".split())
KINDS = ("key", "text", "media", "wait", "url", "app", "page", "obs", "run", "script")
_EXTRA = {"key": {"mods"}, "run": {"cwd", "timeout"}, "script": {"cwd", "timeout"}}
_APP_ID = re.compile(r"[0-9a-f]{12}")
_IMG_ID = re.compile(r"[0-9a-f]{16}")


class MacroError(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


@dataclass
class Loaded:
    pages: list
    rev: str
    readonly: bool
    warning: str | None


def _key(label, key, mods, icon, bid):
    return {"id": bid, "label": label, "icon": icon, "color": "accent",
            "steps": [{"key": key, "mods": mods}]}


def _run(label, argv, icon, bid):
    return {"id": bid, "label": label, "icon": icon, "color": "accent", "steps": [{"run": argv}]}


# What a new install starts with: only things every Windows 11 PC has.
SEED_PAGES = [{"id": "p-main", "name": "Windows", "buttons": [
    _key("Switch App", "tab", ["alt"], "app", "b-switch"),
    _key("Close Window", "f4", ["alt"], "close", "b-close"),
    _key("Show Desktop", "d", ["win"], "monitor", "b-desktop"),
    _key("File Explorer", "e", ["win"], "folder", "b-explorer"),
    _key("Snip Screen", "s", ["win", "shift"], "camera", "b-shot"),
    _key("Task Manager", "esc", ["ctrl", "shift"], "chart", "b-taskmgr"),
]}, {"id": "p-power", "name": "Power", "buttons": [
    _run("Lock PC", ["rundll32.exe", "user32.dll,LockWorkStation"], "lock", "b-lock"),
    _run("Sleep", ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], "moon", "b-sleep"),
]}]


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def is_protected(button: dict) -> bool:
    steps = button.get("steps")
    return isinstance(steps, list) and any(isinstance(s, dict) and ("run" in s or "script" in s) for s in steps)


def _step_errors(s, allow_protected: bool) -> tuple[list[str], int]:
    """Errors never echo values (they may be command text). Returns (errors, wait ms)."""
    if not isinstance(s, dict):
        return ["step is not an object"], 0
    kinds = [k for k in KINDS if k in s]
    if len(kinds) != 1:
        return ["step needs exactly one kind"], 0
    k = kinds[0]
    if set(s) - {k} - _EXTRA.get(k, set()):
        return [f"{k} step has unknown fields"], 0
    v = s[k]
    if k == "key":
        mods = s.get("mods", [])
        if (not isinstance(v, str) or v not in KEY_NAMES or not isinstance(mods, list)
                or not all(isinstance(m, str) and m in MODS for m in mods)):
            return ["bad key or mods"], 0
    elif k == "text":
        if not isinstance(v, str) or not 1 <= len(v) <= MAX_TEXT:
            return ["bad text"], 0
    elif k == "media":
        if not isinstance(v, str) or v not in MEDIA:
            return ["bad media"], 0
    elif k == "wait":
        if not _num(v) or not 0 <= v <= MAX_WAIT:
            return ["bad wait"], 0
        return [], v
    elif k == "url":
        if not (isinstance(v, str) and len(v) <= 2048 and url_ok(v)):
            return ["bad url"], 0
    elif k == "app":
        if not isinstance(v, str) or not _APP_ID.fullmatch(v):
            return ["bad app id"], 0
    elif k == "page":  # a folder key: the phone opens that page
        if not isinstance(v, str) or not 1 <= len(v) <= 64:
            return ["bad page"], 0
    elif k == "obs":
        if not (isinstance(v, str) and (v in ("record", "stream") or (v.startswith("scene:") and 7 <= len(v) <= 200))):
            return ["bad OBS action"], 0
    else:  # run / script
        if not allow_protected:
            return [f"{k} steps cannot be authored here"], 0
        if k == "run":
            ok = isinstance(v, list) and 0 < len(v) <= MAX_ARGV and all(isinstance(a, str) and a for a in v)
        else:
            ok = isinstance(v, str) and bool(v)
        if not ok:
            return [f"bad {k}"], 0
        if "cwd" in s and not isinstance(s["cwd"], str):
            return ["bad cwd"], 0
        if "timeout" in s and not (_num(s["timeout"]) and 1 <= s["timeout"] <= 300):
            return ["bad timeout"], 0
    return [], 0


def _button_errors(b, allow_protected: bool) -> list[str]:
    if not isinstance(b, dict):
        return ["button is not an object"]
    errs = []
    if not isinstance(b.get("label"), str) or not 1 <= len(b["label"]) <= MAX_LABEL:
        errs.append("bad label")
    color = b.get("color", "accent")
    if not isinstance(color, str) or color not in COLORS:
        errs.append("bad color")
    icon = b.get("icon", "bolt")
    if not isinstance(icon, str) or not 1 <= len(icon) <= 24:
        errs.append("bad icon")
    img = b.get("img")
    if img is not None and not (isinstance(img, str) and _IMG_ID.fullmatch(img)):
        errs.append("bad picture")
    steps = b.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        return errs + ["bad steps list"]
    waited = 0
    for i, s in enumerate(steps):
        e, w = _step_errors(s, allow_protected)
        errs += [f"step {i + 1}: {m}" for m in e]
        waited += w
    if waited > MAX_WAIT_TOTAL:
        errs.append("total wait too long")
    return errs


def validate_pages(pages: list, allow_protected: bool, need_ids: bool = False) -> list[str]:
    if not isinstance(pages, list):
        return ["pages is not a list"]
    errs, ids, total = [], set(), 0
    if len(pages) > MAX_PAGES:
        errs.append("too many pages")

    def check_id(x, what):
        i = x.get("id")
        if i in (None, "") and not need_ids:
            return
        if not isinstance(i, str) or not 1 <= len(i) <= 64:
            errs.append(f"{what} has bad id")
        elif i in ids:
            errs.append(f"duplicate id in {what}")
        else:
            ids.add(i)

    for pi, p in enumerate(pages):
        if not isinstance(p, dict) or not isinstance(p.get("buttons"), list):
            errs.append(f"page {pi + 1} malformed")
            continue
        if not isinstance(p.get("name"), str) or not 1 <= len(p["name"]) <= MAX_LABEL:
            errs.append(f"page {pi + 1} bad name")
        check_id(p, f"page {pi + 1}")
        for bi, b in enumerate(p["buttons"]):
            total += 1
            errs += [f"page {pi + 1} button {bi + 1}: {m}" for m in _button_errors(b, allow_protected)]
            if isinstance(b, dict):
                check_id(b, f"page {pi + 1} button {bi + 1}")
    if total > MAX_BUTTONS:
        errs.append("too many buttons")
    return errs


def _fresh(used: set) -> str:
    while (i := secrets.token_hex(4)) in used:
        pass
    used.add(i)
    return i


def _rev(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()[:16]


def _normalize(b: dict) -> dict:
    return {"id": b["id"], "label": b["label"], "icon": b.get("icon", "bolt"),
            "color": b.get("color", "accent"), **({"img": b["img"]} if b.get("img") else {}), "steps": b["steps"]}


class MacroStore:
    def __init__(self, path: Path):
        self.path = path

    def _dump(self, data: dict) -> Loaded:
        pages = data["pages"]
        raw = json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_bytes(raw)
            os.replace(tmp, self.path)
        except OSError:
            tmp.unlink(missing_ok=True)
            raise
        return Loaded(pages, _rev(raw), False, None)

    def _seed(self, warning: str | None = None) -> Loaded:
        data = {"version": 1, "pages": copy.deepcopy(SEED_PAGES)}
        try:
            loaded = self._dump(data)
        except OSError:  # cannot write: serve the defaults from memory, read-only
            raw = json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
            return Loaded(data["pages"], _rev(raw), True, (warning + "; " if warning else "") + "could not write macros.json")
        loaded.warning = warning
        return loaded

    def _quarantine(self) -> str:
        n = int(time.time())
        while (dest := self.path.with_name(f"{self.path.name}.corrupt-{n}")).exists():
            n += 1
        os.replace(self.path, dest)
        return dest.name

    @staticmethod
    def _evaluate(pages: list):
        good, bad = [], 0
        for p in pages:
            ok = [b for b in p["buttons"] if not _button_errors(b, True) and isinstance(b.get("id"), str)]
            bad += len(p["buttons"]) - len(ok)
            good.append({**p, "buttons": ok})
        return good, bad, validate_pages(good, True, need_ids=True)

    def load(self) -> Loaded:
        try:
            raw = self.path.read_bytes()
        except FileNotFoundError:
            return self._seed()
        except OSError:
            return self._seed("could not read macros.json")
        try:
            data = json.loads(raw.decode("utf-8-sig"))
            pages = data["pages"]
            if data.get("version") != 1 or not isinstance(pages, list) or not all(
                    isinstance(p, dict) and isinstance(p.get("buttons"), list) for p in pages):
                raise ValueError
            fixed = copy.deepcopy(pages)  # hand-written ids are optional: assign missing ones and persist
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            try:
                name = self._quarantine()
            except OSError:
                return self._seed("macros.json is unreadable and could not be renamed")
            return self._seed(f"macros.json was unreadable; renamed to {name} and reset to the defaults")
        used = {x["id"] for p in fixed for x in [p, *p["buttons"]]
                if isinstance(x, dict) and isinstance(x.get("id"), str) and x["id"]}
        changed = False
        for p in fixed:
            for x in [p, *[b for b in p["buttons"] if isinstance(b, dict)]]:
                if x.get("id") in (None, ""):
                    x["id"] = _fresh(used)
                    changed = True
        if changed:
            g, nb, other = self._evaluate(fixed)
            if not nb and not other:
                data["pages"] = fixed
                try:
                    return self._dump(data)
                except OSError:
                    g, _, _ = self._evaluate(pages)
                    return Loaded(g, _rev(raw), True, "could not write macros.json")
        good, bad, other = self._evaluate(pages)
        if not bad and not other:
            return Loaded(pages, _rev(raw), False, None)
        why = f"{bad} invalid button(s) skipped" if bad else other[0]
        return Loaded(good, _rev(raw), True, f"macros.json has errors ({why}); editing is disabled until it is fixed")

    def button(self, button_id: str) -> dict | None:
        for p in self.load().pages:
            for b in p["buttons"]:
                if b.get("id") == button_id:
                    return copy.deepcopy(b)
        return None

    def save(self, pages: list, rev: str, trusted: bool = False) -> Loaded:
        """trusted=True only for the loopback desktop window: command steps are taken as sent (still validated)."""
        cur = self.load()
        if cur.rev != rev:
            raise MacroError("stale", "macros changed on the PC")
        if cur.readonly:
            raise MacroError("readonly", "macros.json has errors")
        stored = {b["id"]: b for p in cur.pages for b in p["buttons"] if is_protected(b)}
        if not isinstance(pages, list) or not all(
                isinstance(p, dict) and isinstance(p.get("buttons"), list) and all(isinstance(b, dict) for b in p["buttons"])
                for p in pages):
            raise MacroError("invalid", "pages malformed")
        merged = copy.deepcopy(pages)
        for p in merged:
            for x in [p, *p["buttons"]]:
                if x.get("id") in (None, ""):  # null/empty id means "assign one"
                    x.pop("id", None)
            for b in p["buttons"]:
                if trusted:
                    continue
                if isinstance(b.get("id"), str) and b["id"] in stored:
                    b["steps"] = copy.deepcopy(stored[b["id"]]["steps"])
                elif is_protected(b):
                    raise MacroError("invalid", "command steps cannot be created from the phone")
        errs = validate_pages(merged, True)
        if errs:
            raise MacroError("invalid", errs[0])
        used = {x["id"] for p in merged for x in [p, *p["buttons"]] if "id" in x}
        fresh = lambda: _fresh(used)

        for p in merged:
            p.setdefault("id", fresh())
            p["buttons"] = [_normalize({**b, "id": b["id"] if "id" in b else fresh()}) for b in p["buttons"]]
        try:
            return self._dump({"version": 1, "pages": [
                {"id": p["id"], "name": p["name"], "buttons": p["buttons"]} for p in merged]})
        except OSError:
            raise MacroError("write_failed", "could not write macros.json") from None


def public_view(loaded: Loaded) -> dict:
    pages = []
    for p in loaded.pages:
        buttons = []
        for b in p["buttons"]:
            prot = is_protected(b)
            out = {k: b[k] for k in ("id", "label", "icon", "color", "img") if k in b}
            out["protected"] = prot
            if not prot:
                out["steps"] = copy.deepcopy(b["steps"])
            buttons.append(out)
        pages.append({"id": p.get("id"), "name": p.get("name"), "buttons": buttons})
    return {"pages": pages, "rev": loaded.rev, "readonly": loaded.readonly, "warning": loaded.warning}
