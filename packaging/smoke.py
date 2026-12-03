"""Smoke test for a built Couchpad: python packaging/smoke.py <path-to-exe | --dev>

Starts it on a temp PCREMOTE_HOME and a free port (no browser), polls GET / until 200 within 15 s,
checks /firstrun renders a QR, sends a bad hello over /ws and expects the error reply, then kills it.
--dev runs `python -m pcremote` from agent/ instead of an exe. Exit 0 = pass.
"""
import asyncio
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parents[1]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for_200(url: str, timeout: float = 15.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return True
        except OSError:
            time.sleep(0.3)
    return False


async def bad_hello(port: int) -> dict:
    async with aiohttp.ClientSession() as s, s.ws_connect(f"http://127.0.0.1:{port}/ws") as ws:
        await ws.send_json({"t": "hello", "token": "not-a-real-token"})
        return await asyncio.wait_for(ws.receive_json(), 5)


def run(cmd: list[str], cwd: Path | None) -> int:
    port = free_port()
    home = tempfile.mkdtemp(prefix="couchpad-smoke-")
    env = {**os.environ, "PCREMOTE_HOME": home, "PCREMOTE_NO_BROWSER": "1"}
    try:
        proc = subprocess.Popen([*cmd, "--port", str(port)], cwd=cwd, env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        print(f"FAIL: cannot start {cmd[0]}: {e}")
        return 1
    try:
        base = f"http://127.0.0.1:{port}"
        if not wait_for_200(base + "/"):
            print(f"FAIL: GET / never returned 200 (process exit code {proc.poll()})")
            return 1
        with urllib.request.urlopen(base + "/firstrun", timeout=5) as r:
            if b"<svg" not in r.read():
                print("FAIL: /firstrun has no QR")
                return 1
        reply = asyncio.run(bad_hello(port))
        if reply.get("t") != "err" or reply.get("reason") != "bad_token":
            print(f"FAIL: unexpected /ws reply {reply}")
            return 1
        print(f"PASS on port {port}")
        return 0
    except Exception as e:
        print(f"FAIL: {type(e).__name__}: {e}")
        return 1
    finally:
        proc.kill()
        proc.wait()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    if sys.argv[1] == "--dev":
        sys.exit(run([sys.executable, "-m", "pcremote"], ROOT / "agent"))
    sys.exit(run([str(Path(sys.argv[1]).resolve())], None))
