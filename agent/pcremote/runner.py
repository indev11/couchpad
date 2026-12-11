import asyncio
from dataclasses import dataclass

from .launcher import AppNotFound


@dataclass
class RunResult:
    ok: bool
    step: int | None
    error: str | None


class Busy(Exception):
    def __init__(self, running: str):
        super().__init__(running)
        self.running = running


class MacroRunner:
    def __init__(self, backend, launcher, sleep=asyncio.sleep, admin_front=None, obs=None):
        self.backend, self.launcher, self.sleep, self.obs = backend, launcher, sleep, obs
        # admin mode only: macros.json can be changed by any program, so a macro may press one key combination in
        # an administrator window, but never type text or a sequence there.
        self.admin_front = admin_front
        self.running: str | None = None

    async def run(self, button: dict) -> RunResult:
        if self.running is not None:
            raise Busy(self.running)
        self.running = button["id"]
        try:
            many = sum("key" in s or "text" in s for s in button["steps"]) > 1
            for i, s in enumerate(button["steps"]):
                if self.admin_front and ("text" in s or ("key" in s and many)) and self.admin_front():
                    return RunResult(False, i, "admin window")
                err = await self._step(s)
                if err:
                    return RunResult(False, i, err)
            return RunResult(True, None, None)
        finally:
            self.running = None

    async def _step(self, s: dict) -> str | None:
        loop, ln = asyncio.get_running_loop(), self.launcher
        try:
            if "key" in s:
                self.backend.key(s["key"], s.get("mods", []))
            elif "text" in s:
                self.backend.text(s["text"])
            elif "media" in s:
                self.backend.media(s["media"])
            elif "wait" in s:
                await self.sleep(s["wait"] / 1000)
            elif "url" in s:
                await loop.run_in_executor(None, ln.open_url, s["url"])
            elif "page" in s:
                pass  # a folder key: nothing happens on the PC
            elif "obs" in s:
                if self.obs is None or not self.obs.cfg.obs:
                    return "OBS is off"
                act, _, scene = s["obs"].partition(":")
                await self.obs.act(act, scene or None)
            elif "app" in s:
                await loop.run_in_executor(None, ln.open_app, s["app"])
            elif "run" in s or "script" in s:
                code, err = await loop.run_in_executor(
                    None, ln.run, s.get("run"), s.get("script"), s.get("cwd"), s.get("timeout"))
                return err or (f"exit {code}" if code else None)
            else:
                return "invalid step"
        except AppNotFound:
            return "app_not_found"
        except ValueError:
            return "invalid url" if "url" in s else "error"
        except Exception:
            return "error"
        return None
