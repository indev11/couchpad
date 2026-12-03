import ipaddress
import socket
import subprocess
from urllib.parse import urlsplit

RULE = "PC Remote"
CGNAT = ipaddress.ip_network("100.64.0.0/10")  # Tailscale / carrier-grade NAT


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # UDP: no packet sent, just picks the outbound interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def is_private_peer(ip: str) -> bool:
    """True for RFC1918, CGNAT (Tailscale), link-local and loopback peers (v4 or v6). Garbage is not private."""
    try:
        a = ipaddress.ip_address(ip.split("%")[0])  # drop an IPv6 zone id like fe80::1%eth0
    except ValueError:
        return False
    a = getattr(a, "ipv4_mapped", None) or a  # ::ffff:192.168.1.5 from a dual-stack socket
    return a.is_loopback or a.is_link_local or (a.is_private and not a.is_unspecified) or (a.version == 4 and a in CGNAT)


def _adapter_ips() -> list[str]:
    try:
        return [i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        return []


def lan_addresses() -> list[str]:
    """Private IPv4s, default-route adapter first. Loopback, link-local (169.254) and public are dropped."""
    out: list[str] = []
    for ip in [lan_ip(), *_adapter_ips()]:
        try:
            a = ipaddress.IPv4Address(ip)
        except ValueError:
            continue
        if a.is_private and not (a.is_loopback or a.is_link_local or a.is_unspecified) and ip not in out:
            out.append(ip)
    return out


def hostname() -> str:
    return socket.gethostname()


def host_ok(host_header: str, own: str | None = None) -> bool:
    """Host for /ws: an IP literal, localhost, this PC's name or <name>.local. Any other name could be DNS rebinding."""
    try:
        name = urlsplit("//" + host_header).hostname
    except ValueError:
        return False
    if not name:
        return False
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        pass
    own = (own or hostname()).lower()
    return name in ("localhost", own, own + ".local")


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
