"""CI only: a Couchpad server that controls nothing, to prove the built app can reach one.

Accepts the single token the smoke build of the app is given. Exits 0 once the app has signed in and asked
for the device list (a full round trip), 1 if that has not happened in time. Listens on loopback only.
"""
import asyncio
import sys
import tempfile
from pathlib import Path

from aiohttp import web

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent"))

from pcremote.auth import Device, DeviceStore, PairingState  # noqa: E402
from pcremote.config import Config  # noqa: E402
from pcremote.server import make_app  # noqa: E402

TOKEN = "ci-smoke-token"
WAIT = 600  # the simulator can take minutes to boot
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765  # the app in CI is told 8765


class Store(DeviceStore):
    seen = None

    def verify(self, token):
        return Device(id="ci", name="ci", added="") if token == TOKEN else None

    def list(self):
        self.seen.set()
        return []


class Nothing:
    def __getattr__(self, name):
        return lambda *a, **k: None


async def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        store = Store(Path(tmp) / "devices.json")
        store.seen = asyncio.Event()
        app = make_app(Config(), Nothing(), store, PairingState(), Path(__file__).resolve().parents[1] / "web",
                       keep_awake=lambda on: None, is_locked=lambda: False)
        runner = web.AppRunner(app)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", PORT).start()
        print("listening", flush=True)
        try:
            await asyncio.wait_for(store.seen.wait(), WAIT)
        except asyncio.TimeoutError:
            print("FAIL: the app never connected", flush=True)
            return 1
        else:
            print("OK: the app connected", flush=True)
            await asyncio.sleep(15)  # stay up while the screenshot is taken
            return 0
        finally:
            await runner.cleanup()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
