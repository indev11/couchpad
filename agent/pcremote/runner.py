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
    def __init__(self, backend, launcher, sleep=asyncio.sleep):
        self.backend, self.launcher, self.sleep = backend, launcher, sleep
        self.running: str | None = None

    async def run(self, button: dict) -> RunResult:
        if self.running is not None:
            raise Busy(self.running)
        self.running = button["id"]
        try:
            for i, s in enumerate(button["steps"]):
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
