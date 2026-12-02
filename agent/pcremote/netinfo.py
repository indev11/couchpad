import socket
import subprocess

RULE = "PC Remote"


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # UDP: no packet sent, just picks the outbound interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def hostname() -> str:
    return socket.gethostname()


def firewall_hint(port: int) -> str:
    return f'netsh advfirewall firewall add rule name="{RULE}" dir=in action=allow protocol=TCP localport={port}'


def ensure_firewall_rule(port: int, run=subprocess.run) -> bool:
    """True if the inbound rule exists. Never elevates; the caller prints firewall_hint when False."""
    try:
        r = run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={RULE}"],
                capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0
