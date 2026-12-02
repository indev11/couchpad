import asyncio

import pytest

from pcremote.launcher import AppNotFound
from pcremote.runner import Busy, MacroRunner, RunResult


class FakeBackend:
    def __init__(self):
        self.calls = []

    def key(self, key, mods):
        self.calls.append(("key", key, mods))

    def text(self, s):
        self.calls.append(("text", s))

    def media(self, a):
        self.calls.append(("media", a))


class FakeLauncher:
    def __init__(self, calls, run_result=(0, None), app_exc=None):
        self.calls, self.run_result, self.app_exc = calls, run_result, app_exc

    def open_url(self, u):
        self.calls.append(("url", u))

    def open_app(self, a):
        self.calls.append(("app", a))
        if self.app_exc:
            raise self.app_exc

    def run(self, argv, script, cwd, timeout):
        self.calls.append(("run", argv, script, cwd, timeout))
        return self.run_result


def make(**kw):
    b = FakeBackend()
    slept = []

    async def sleep(s):
        slept.append(s)

    return b, FakeLauncher(b.calls, **kw), slept, sleep


def btn(*steps, id="b1"):
    return {"id": id, "steps": list(steps)}


async def test_steps_run_in_order():
    b, ln, slept, sleep = make()
    r = await MacroRunner(b, ln, sleep).run(btn(
        {"key": "a", "mods": ["ctrl"]}, {"text": "hi"}, {"media": "mute"},
        {"wait": 300}, {"url": "https://x.y"}, {"app": "abc"}))
    assert r == RunResult(True, None, None)
    assert b.calls == [("key", "a", ["ctrl"]), ("text", "hi"), ("media", "mute"),
                       ("url", "https://x.y"), ("app", "abc")]


async def test_wait_uses_injected_sleep_not_real_time():
    b, ln, slept, sleep = make()
    await MacroRunner(b, ln, sleep).run(btn({"wait": 300}))
    assert slept == [0.3]


async def test_aborts_on_first_failure():
    b, ln, _, sleep = make(app_exc=AppNotFound())
    r = await MacroRunner(b, ln, sleep).run(btn({"text": "a"}, {"app": "z"}, {"text": "never"}))
    assert r == RunResult(False, 1, "app_not_found")
    assert ("text", "never") not in b.calls


async def test_nonzero_exit_and_timeout_are_failures():
    for rr, msg in (((2, None), "exit 2"), ((None, "timeout"), "timeout")):
        b, ln, _, sleep = make(run_result=rr)
        r = await MacroRunner(b, ln, sleep).run(btn({"run": ["x"], "timeout": 3}, {"text": "never"}))
        assert r == RunResult(False, 0, msg)
        assert b.calls == [("run", ["x"], None, None, 3)]


async def test_invalid_url_and_unknown_step():
    b, ln, _, sleep = make()
    ln.open_url = lambda u: (_ for _ in ()).throw(ValueError("file:///secret"))
    r = MacroRunner(b, ln, sleep)
    assert await r.run(btn({"url": "file:///secret"})) == RunResult(False, 0, "invalid url")
    assert await r.run(btn({"bogus": 1})) == RunResult(False, 0, "invalid step")


async def test_second_run_while_running_raises_busy():
    b, ln, _, _ = make()
    gate = asyncio.Event()

    async def sleep(s):
        await gate.wait()

    r = MacroRunner(b, ln, sleep)
    t = asyncio.create_task(r.run(btn({"wait": 100}, id="first")))
    await asyncio.sleep(0)
    assert r.running == "first"
    with pytest.raises(Busy) as e:
        await r.run(btn({"text": "x"}, id="second"))
    assert e.value.running == "first"
    gate.set()
    assert (await t).ok and r.running is None
    assert (await r.run(btn({"text": "x"}, id="second"))).ok


async def test_long_wait_does_not_block_event_loop():
    b, ln, _, _ = make()
    gate = asyncio.Event()

    async def sleep(s):
        await gate.wait()

    t = asyncio.create_task(MacroRunner(b, ln, sleep).run(btn({"wait": 2000})))
    other = asyncio.create_task(asyncio.sleep(0))
    await asyncio.wait_for(other, 1)
    assert not t.done()
    gate.set()
    await t


async def test_blocking_launcher_call_runs_off_loop():
    import threading
    import time

    b, ln, _, sleep = make()
    ln.open_url = lambda u: time.sleep(0.3)
    t = asyncio.create_task(MacroRunner(b, ln, sleep).run(btn({"url": "https://x.y"})))
    t0 = time.monotonic()
    await asyncio.sleep(0.01)
    assert time.monotonic() - t0 < 0.2 and not t.done()
    await t


async def test_running_cleared_after_exception():
    b, ln, _, sleep = make()
    b.text = lambda s: (_ for _ in ()).throw(RuntimeError("boom C:/secret"))
    r = MacroRunner(b, ln, sleep)
    res = await r.run(btn({"text": "x"}))
    assert res == RunResult(False, 0, "error") and r.running is None
