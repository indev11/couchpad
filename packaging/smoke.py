"""Smoke test for a built Couchpad: python packaging/smoke.py <path-to-exe | --dev>

Starts it on a temp PCREMOTE_HOME and a free port (no browser), polls GET / until 200 within 15 s,
checks /firstrun lands on the /desktop window (CSP, bundled files, API with the page's CSRF token and a QR), sends a bad hello over /ws and expects the error reply, then kills it.
--dev runs `python -m pcremote` from agent/ instead of an exe. Exit 0 = pass.
"""
import asyncio
import http.cookiejar
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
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


def check_desktop(base: str, home: Path) -> str | None:
    """Without the launch key the window refuses; with it (from the data folder, like the tray) /desktop/login
    sets a cookie, /firstrun lands on /desktop with a CSP, the files are bundled and the API answers."""
    try:
        urllib.request.urlopen(base + "/firstrun", timeout=5)
        return "/firstrun answered without the launch cookie"
    except urllib.error.HTTPError as e:
        if e.code != 403:
            return f"/firstrun without the cookie gave {e.code}, not 403"
    key = (home / "desktop.key").read_text().strip()
    web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    web.open(f"{base}/desktop/login?k={key}", timeout=5).read()
    with web.open(base + "/firstrun", timeout=5) as r:
        html = r.read().decode()
        if urllib.parse.urlsplit(r.url).path != "/desktop" or "default-src 'self'" not in r.headers.get("Content-Security-Policy", ""):
            return "/firstrun did not land on /desktop with a CSP"
    m = re.search(r'name="csrf" content="([^"]+)"', html)
    if not m:
        return "/desktop has no CSRF token"
    for f in ("app.js", "model.js", "desktop.css"):
        with web.open(f"{base}/desktop/{f}", timeout=5) as r:
            if r.status != 200 or not r.read():
                return f"/desktop/{f} missing"
    req = urllib.request.Request(base + "/desktop/api/connect", headers={"X-Couchpad-CSRF": m[1]})
    with web.open(req, timeout=5) as r:
        if "<svg" not in json.loads(r.read())["qr"]:
            return "/desktop/api/connect has no QR"
    return None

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
        problem = check_desktop(base, Path(home))
        if problem:
            print(f"FAIL: {problem}")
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
