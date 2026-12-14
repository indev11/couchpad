import argparse
import asyncio
import ctypes
import errno
import logging
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from aiohttp import web

from . import admin, autostart, netinfo, qr, tls, tray, unlock, update, window
from .auth import DeviceStore, PairingState
from .config import appdata_dir, load
from .desktop import BUSY_KEY, PUBLISH_KEY, THEME_HOOKS, UPDATE_KEY, read_key
from .launcher import Launcher
from . import power
from .nowplaying import NowPlaying
from .obs import Obs
from .macros import MacroStore
from .runner import MacroRunner
from .server import make_app
from .backends import make_backend

WEB_DIR = (Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]) / "web"
IN_USE = {errno.EADDRINUSE, 10048}


def pairing_event_printer(out=print):
    msgs = {"locked": "Pairing locked for 60 s after 5 wrong PINs.",
            "disabled": "Pairing disabled after repeated wrong PINs; press New PIN in the Couchpad window."}
    return lambda kind: out(msgs[kind])


async def watch_pin(pairing, out=print, interval: float = 1.0, show_qr=None, address=None) -> None:
    """Reprint when the PIN rotates, or when this PC's address changes (address() is checked every 15 ticks)."""
    last, ip, tick = pairing.pin, None, 0
    while True:
        await asyncio.sleep(interval)
        pin, now = pairing.pin, ip
        if address and tick % 15 == 0:
            now = await asyncio.get_running_loop().run_in_executor(None, address)
        tick += 1
        moved, ip = ip is not None and now != ip, now
        if pin != last or moved:
            last = pin
            out(f"Address changed: {now}" if moved else f"Pairing PIN: {pin}")
            if show_qr:
                show_qr(pin)


def alert(message: str) -> None:
    """The packaged app has no console: say it in a message box too."""
    print(message, file=sys.stderr, flush=True)
    if sys.platform == "win32" and getattr(sys, "frozen", False) and not os.environ.get("PCREMOTE_NO_BROWSER"):
        ctypes.windll.user32.MessageBoxW(None, message, "Couchpad", 0x30)


def key_works(port: int) -> bool:
    """False when the instance on this port belongs to another account: our launch key is not its key."""
    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a):
            return None
    url = f"http://127.0.0.1:{port}/desktop/login?k={read_key() or ''}"
    try:
        urllib.request.build_opener(Stay).open(url, timeout=2)
    except urllib.error.HTTPError as e:
        return e.code == 302
    except Exception:
        return False
    return True


def is_couchpad(port: int) -> bool:
    """Signal whatever holds the port: only a Couchpad page counts as 'already running'."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as r:
            return b"<title>Couchpad</title>" in r.read(4096)
    except Exception:
        return False


def opens_window(frozen: bool, first_launch: bool, background: bool) -> bool:
    """Clicking the app shows the window; starting at sign-in (--background) stays in the tray."""
    return first_launch or (frozen and not background)


def extras(cfg) -> dict:
    """Window list, clipboard and volume mixer are Windows only; OBS works anywhere."""
    found = {"obs": Obs(cfg)}
    if sys.platform == "win32":
        from .mixer import Mixer
        from .winctl import Desk
        found.update(desk=Desk(), mixer=Mixer())
    return found


def unlocker():
    """Unlocking from the phone app: only in admin mode, and only when it was ticked in the installer."""
    public = unlock.public_key() if admin.active() else None
    return unlock.Unlocker(admin.here(), public) if public else None


async def _serve(cfg, store, pairing, use_tray=False, background=False) -> int:
    first_launch = not store.path.exists()
    try:
        backend = make_backend(cfg.fullscreen_key)
    except Exception as e:
        alert(f"Couchpad cannot control the mouse and keyboard on this computer: {e}\n"
              "On Linux your user needs write access to /dev/uinput (see the README).")
        return 1
    if sys.platform == "darwin" and not backend.accessibility_granted():
        print("macOS is ignoring Couchpad: allow it in System Settings, Privacy and Security, Accessibility.", flush=True)
    launcher = Launcher()
    macros = MacroStore(appdata_dir() / "macros.json")
    try:
        warning = macros.load().warning
    except Exception as e:  # a bad macros file must never stop the agent
        warning = f"could not load macros ({type(e).__name__})"
    if warning:
        print(f"Macros: {warning}", flush=True)
    icon = None

    def paired(name):
        print(f"New phone paired: {name}", flush=True)
        if icon is not None:
            icon.notify(f"{name} can now control this PC. Not you? Open Couchpad, Phones, Revoke.", "New phone paired")

    store.prune(cfg.expire_days)
    found = extras(cfg)
    runs = MacroRunner(backend, launcher, admin_front=power.foreground_elevated if admin.active() else None, obs=found.get("obs"))
    if admin.active() and (admin.here() / ".secure").exists():  # macros keep the plain backend: never on UAC
        from .secure import SecureBackend
        backend = SecureBackend(backend, power.is_locked)
    certs, secure_context = appdata_dir() / "tls", None
    try:
        tls.ensure(certs, netinfo.hostname(), netinfo.lan_addresses() or [netinfo.lan_ip()])
        secure_context = tls.context(certs)
    except Exception as e:  # without HTTPS, "require encryption" keeps phones out rather than fall back
        print(f"HTTPS is not available: {type(e).__name__}: {e}", flush=True)
        certs = None
    app = make_app(cfg, backend, store, pairing, WEB_DIR, macros, runs, launcher, NowPlaying(), certs=certs,
                   window_gate=use_tray, on_paired=paired, refuse_local=admin.active(), unlocker=unlocker(), **found)
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        await web.TCPSite(runner, "0.0.0.0", cfg.port).start()
    except OSError as e:
        await runner.cleanup()
        if e.errno in IN_USE and is_couchpad(cfg.port):
            if not key_works(cfg.port):
                alert(f"Couchpad is already running under another account on this computer (port {cfg.port}). "
                      "Quit it there, or choose another port.")
                return 1
            print("Couchpad is already running.", flush=True)
            tray.open_page(cfg.port)
            return 0
        change = f'Change "port" in {appdata_dir() / "config.json"}'
        if e.errno in IN_USE:
            alert(f"Port {cfg.port} is in use. {change} or close the other program.")
        elif e.errno in (errno.EACCES, 10013):
            alert(f"Windows has reserved port {cfg.port} (Hyper-V, WSL and Docker do this). {change}.")
        else:
            alert(f"Cannot listen on port {cfg.port}: {e.strerror or e}")
        return 1
    app[PUBLISH_KEY]()
    if secure_context is not None:
        try:
            await web.TCPSite(runner, "0.0.0.0", cfg.tls_port, ssl_context=secure_context).start()
        except OSError as e:
            alert(f"Couchpad cannot use port {cfg.tls_port} for HTTPS: {e.strerror or e}")
    addrs = netinfo.lan_addresses() or [netinfo.lan_ip()]
    ip = addrs[0]
    print(f"Open on phone: http://{ip}:{cfg.port}  (or http://{netinfo.hostname()}.local:{cfg.port})")
    if len(addrs) > 1:
        print("Other addresses if that one does not connect: "
              + ", ".join(f"http://{a}:{cfg.port}" for a in addrs[1:]), flush=True)
    print(f"Pairing PIN: {pairing.pin}", flush=True)

    def current_ip():
        return (netinfo.lan_addresses() or [netinfo.lan_ip()])[0]

    def show_qr(pin):
        ip = current_ip()
        qr.print_qr(qr.pairing_url(ip, cfg.port, pin), lambda s: print(s, flush=True))
    show_qr(pairing.pin)
    loop = asyncio.get_running_loop()
    program = netinfo.process_image()
    problem = await loop.run_in_executor(None, netinfo.reachability, ip, cfg.port, program)
    if problem == "public":
        print("Phones are blocked: this network is set to Public. If it is your home network, set it to Private "
              "in Windows network settings.", flush=True)
    elif problem:
        print("Phones are blocked by Windows Firewall. Run in an Administrator Command Prompt:\n  "
              + netinfo.firewall_hint(cfg.port, program), flush=True)
    watcher = asyncio.create_task(watch_pin(pairing, lambda s: print(s, flush=True), show_qr=show_qr, address=current_ip))
    def announce(message):
        print(message, flush=True)
        if icon is not None:
            icon.notify(message, "Couchpad update")

    async def renew():  # a new address needs a new certificate; new connections pick it up
        while secure_context is not None:
            await asyncio.sleep(30)
            try:
                if await loop.run_in_executor(None, lambda: tls.ensure(certs, netinfo.hostname(), netinfo.lan_addresses())):
                    secure_context.load_cert_chain(certs / tls.CERT, certs / tls.KEY)
            except Exception:
                logging.getLogger("pcremote").debug("certificate not renewed", exc_info=True)

    renewal = asyncio.create_task(renew())
    updates = asyncio.create_task(update.watch(cfg, app[BUSY_KEY], app[UPDATE_KEY], announce))
    stop = asyncio.Event()
    icon = tray.start(cfg.port, cfg.theme, macros.path, lambda: loop.call_soon_threadsafe(stop.set)) if use_tray else None
    if icon is not None:  # the tray logo follows the colour picked in the window
        app[THEME_HOOKS].append(lambda name: setattr(icon, "icon", tray.mark(name)))
    asked = admin.active() and update.take_window_request()  # "Update and restart" was pressed in the window
    if asked or opens_window(getattr(sys, "frozen", False), first_launch, background):
        tray.open_page(cfg.port)
    try:
        await stop.wait()
    finally:
        if icon is not None:
            icon.stop()
        watcher.cancel()
        updates.cancel()
        renewal.cancel()
        await runner.cleanup()
    return 0


def serve(port: int | None = None, use_tray: bool = False, background: bool = False) -> int:
    cfg = load()
    if port:
        cfg.port = port
    store = DeviceStore(appdata_dir() / "devices.json")
    try:
        return asyncio.run(_serve(cfg, store, PairingState(on_event=pairing_event_printer(lambda s: print(s, flush=True))), use_tray, background))
    except KeyboardInterrupt:
        return 0


def hand_over(background: bool, port: int | None = None, sleep=time.sleep) -> bool:
    """With admin mode installed, an ordinary start only starts the admin copy and shows its window."""
    if admin.elevated() or not admin.installed() or not admin.start_task():
        return False
    if not background:
        port = port or load().port
        for _ in range(50):
            if is_couchpad(port):
                tray.open_page(port)
                break
            sleep(0.2)
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pcremote")
    ap.add_argument("--port", type=int, help="listen port (overrides config.json)")
    ap.add_argument("--tray", dest="tray", action="store_true", default=getattr(sys, "frozen", False),
                    help="show a tray icon (default for the packaged app)")
    ap.add_argument("--no-tray", dest="tray", action="store_false", help="console only (default for python -m pcremote)")
    ap.add_argument("--background", action="store_true", help="do not open the window (used at sign-in)")
    sub = ap.add_subparsers(dest="cmd")
    dev = sub.add_parser("devices").add_subparsers(dest="action", required=True)
    dev.add_parser("list")
    dev.add_parser("revoke").add_argument("id")
    sub.add_parser("autostart").add_argument("state", choices=["on", "off", "status"])
    sub.add_parser("desktop", help="open the Couchpad window of the running instance")
    sub.add_parser("window").add_argument("path")  # internal: the window process that open_page starts
    sub.add_parser("shell-open").add_argument("target")  # internal: admin mode opens things with this
    adm = sub.add_parser("admin")  # run by the installer, elevated
    adm.add_argument("state", choices=["on", "off"])
    adm.add_argument("--unlock", action="store_true", help="let the phone app unlock this PC")
    adm.add_argument("--secure", action="store_true", help="control UAC prompts and the lock screen")
    sub.add_parser("unlock").add_argument("--here", action="store_true")  # internal: the SYSTEM task
    inp = sub.add_parser("input")  # internal: the SYSTEM task, and a self-test
    inp.add_argument("--here", action="store_true")
    inp.add_argument("--check", action="store_true", help="from the admin copy: does input reach the helper?")
    a = ap.parse_args(argv)

    if admin.active():
        admin.scrub(temp=admin.here() / "tmp")
    if a.cmd == "shell-open":
        os.startfile(a.target)  # noqa: S606
        return 0
    if a.cmd == "admin":
        admin.setup(a.state == "on")
        unlock.setup(a.state == "on" and a.unlock)
        if sys.platform == "win32":
            from . import secure
            secure.setup(a.state == "on" and a.secure)
        return 0
    if a.cmd == "input":
        from . import secure
        return secure.main(a.here, a.check)
    if a.cmd == "unlock":
        return unlock.main(a.here)
    if a.cmd == "window":
        port = a.port or load().port
        url = tray.local_url(port, tray.login_path(a.path, read_key()))
        try:
            window.show(url, load().theme)
        except Exception as e:  # no WebView2 or .NET: the browser still works
            print(f"No window of our own ({type(e).__name__}: {e}); using the browser.", flush=True)
            tray.open_page(port, a.path, native=False)
        return 0

    if a.cmd == "desktop":
        port = a.port or load().port
        if not is_couchpad(port):
            print(f"Couchpad is not running on port {port}. Start it first.")
            return 1
        print(f"Opening {tray.local_url(port)}")
        tray.open_page(port)
        return 0
    if a.cmd == "devices":
        store = DeviceStore(appdata_dir() / "devices.json")
        if a.action == "list":
            rows = store.list()
            if not rows:
                print("No devices paired.")
            for d in rows:
                print(f"{d.id}  {d.name}  added {d.added}  last seen {d.seen or 'not recorded'}")
            return 0
        d = next((d for d in store.list() if d.id == a.id), None)
        if d is None or not store.revoke(a.id):
            print("No such device.")
            return 1
        print(f"Revoked {d.name}.")
        return 0
    if a.cmd == "autostart":
        if a.state == "on":
            autostart.enable()
        elif a.state == "off":
            autostart.disable()
        print("Autostart is " + ("on" if autostart.is_enabled() else "off") + ".")
        return 0
    if getattr(sys, "frozen", False) and not a.port and hand_over(a.background):
        return 0
    return serve(a.port, a.tray, a.background)


if __name__ == "__main__":
    sys.exit(main())
