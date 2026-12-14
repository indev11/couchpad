import ctypes
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import time
from urllib.parse import urlsplit

RULE = "Couchpad"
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


_ADAPTERS_PS = r"""$ErrorActionPreference='SilentlyContinue'
$gw = @(Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' | ForEach-Object InterfaceIndex)
@(Get-NetIPAddress -AddressFamily IPv4 | ForEach-Object {
  $a = Get-NetAdapter -InterfaceIndex $_.InterfaceIndex
  if (-not $a -or $a.Status -eq 'Up') {
    @{ip=$_.IPAddress; name=$_.InterfaceAlias; desc=[string]$a.InterfaceDescription; hw=[bool]$a.HardwareInterface; gw=($gw -contains $_.InterfaceIndex); mac=[string]$a.MacAddress; prefix=[int]$_.PrefixLength}
  } }) | ConvertTo-Json -Compress
"""
VPN_RE = re.compile(r"vpn|mullvad|wireguard|wintun|tap-windows|openvpn|zerotier|nordlynx|proton|anyconnect|fortinet|zscaler|warp", re.I)
_CACHE = {"at": 0.0, "key": None, "rows": None}
# Asking Windows starts PowerShell (about 2.5 CPU-seconds), so only when this PC's addresses change, plus now and then
# for what the addresses cannot show (a renamed adapter, a new gateway).
_REFRESH = 600


def _windows_adapters(run=subprocess.run) -> list[dict] | None:
    """Adapter facts from Windows, or None where we cannot ask."""
    if sys.platform != "win32":
        return None
    key = (lan_ip(), *sorted(_adapter_ips()))  # in-process and instant
    if key == _CACHE["key"] and time.monotonic() - _CACHE["at"] < _REFRESH:
        return _CACHE["rows"]
    rows = _ask_windows(run)
    _CACHE.update(at=time.monotonic(), key=key, rows=rows)  # a failure is remembered too, not retried every call
    return rows


def _ask_windows(run) -> list[dict] | None:
    try:
        r = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _ADAPTERS_PS], capture_output=True,
                text=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        rows = json.loads(r.stdout)
        rows = [x for x in ([rows] if isinstance(rows, dict) else rows) if isinstance(x, dict) and isinstance(x.get("ip"), str)]
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        return None
    return rows or None


def _usable(ip: str) -> bool:
    try:
        a = ipaddress.IPv4Address(ip)
    except ValueError:
        return False
    return (a.is_private or a in CGNAT) and not (a.is_loopback or a.is_link_local or a.is_unspecified)


def _kind(row: dict) -> str:
    text = f"{row.get('name', '')} {row.get('desc', '')}"
    if "tailscale" in text.lower():
        return "tailscale"
    if VPN_RE.search(text):
        return "vpn"
    if row.get("gw"):
        return "lan" if row.get("hw") else "bridged"  # bridged: e.g. a Hyper-V external switch carrying the real LAN
    return "lan" if row.get("hw") else "virtual"


# What a phone on the same Wi-Fi can most likely reach comes first.
_RANK = {"lan": 0, "bridged": 1, "unknown": 2, "virtual": 3, "tailscale": 4, "vpn": 5}

# An iPhone's hotspot, usually plugged in to sideload the app: Windows marks it Public, where the firewall
# rule does not apply, and the same phone is also on the home network. So any other network goes first.
_PHONE_TETHER = "172.20.10."


def networks() -> list[dict]:
    """[{ip, name, kind}] best first. Without adapter facts: the default-route address first."""
    rows = _windows_adapters()
    if rows is None:
        rows = [{"ip": ip, "name": "", "kind": "unknown"} for ip in [lan_ip(), *_adapter_ips()]]
    out, seen = [], set()
    for r in sorted((dict(r, kind=r.get("kind") or _kind(r)) for r in rows),
                    key=lambda r: (_RANK[r["kind"]], r["ip"].startswith(_PHONE_TETHER), not r.get("gw", False))):
        if _usable(r["ip"]) and r["ip"] not in seen:
            seen.add(r["ip"])
            out.append({"ip": r["ip"], "name": r.get("name", ""), "kind": r["kind"]})
    return out


def lan_addresses() -> list[str]:
    """IPv4s a phone might use, best first. Loopback, link-local (169.254) and public are dropped."""
    return [x["ip"] for x in networks()]


def wake_info() -> dict | None:
    """What a phone needs to wake this PC: {mac, broadcast} of the best network, or None where unknown."""
    rows = _windows_adapters()
    if not rows:  # only Windows tells us a MAC; do not look up addresses for nothing, it takes seconds on some Macs
        return None  # and the phone gives up on a slow hello
    best = next(iter(networks()), None)
    row = next((r for r in rows if best and r["ip"] == best["ip"]), None)
    if not row or best["kind"] not in ("lan", "bridged"):
        return None
    mac = str(row.get("mac", "")).replace("-", ":").upper()
    if not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", mac):
        return None
    net = ipaddress.ip_network(f"{row['ip']}/{row.get('prefix') or 24}", strict=False)
    return {"mac": mac, "broadcast": str(net.broadcast_address)}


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


def firewall_hint(port: int, program: str | None = None) -> str:
    """Command for an Administrator Command Prompt. With a program path it also clears that program's Block rules."""
    add = f'netsh advfirewall firewall add rule name="{RULE}" dir=in action=allow protocol=TCP localport={port}'
    if program:
        add = (f'netsh advfirewall firewall delete rule name=all dir=in program="{program}" & '
               f'netsh advfirewall firewall add rule name="Couchpad" dir=in action=allow program="{program}" '
               "profile=private enable=yes")
    return add


def process_image() -> str | None:
    """The exe Windows Firewall sees (a venv python.exe is only a launcher); None off Windows."""
    if sys.platform != "win32":
        return None
    buf = ctypes.create_unicode_buffer(32768)
    return buf.value if ctypes.windll.kernel32.GetModuleFileNameW(None, buf, len(buf)) else None


# Read-only, needs no administrator. Inputs arrive in CP_IP, CP_PORT and CP_EXE.
_REACH_PS = r"""$ErrorActionPreference='Stop'
$i = (Get-NetIPAddress -IPAddress $env:CP_IP).InterfaceIndex
$cat = [string](Get-NetConnectionProfile -InterfaceIndex $i).NetworkCategory
$bit = @{Public=4; Private=2; DomainAuthenticated=1}[$cat]
$fw = New-Object -ComObject HNetCfg.FwPolicy2
$a = @($fw.Rules | Where-Object { $_.Direction -eq 1 -and $_.Enabled -and ($_.Profiles -band $bit) -and
  $(if ($_.ApplicationName) { [Environment]::ExpandEnvironmentVariables($_.ApplicationName) -eq $env:CP_EXE }
    else { ($_.Protocol -in 6,256) -and (($_.LocalPorts -split ',') -contains $env:CP_PORT) }) } | ForEach-Object { [int]$_.Action })
@{category=$cat; enabled=[bool]$fw.FirewallEnabled($bit); block=($a -contains 0); allow=($a -contains 1)} | ConvertTo-Json -Compress
"""


def reachability(ip: str, port: int, program: str | None, run=subprocess.run) -> str | None:
    """Why a phone could not connect: "public", "blocked", "no_rule", or None (fine, or we cannot tell)."""
    if not program:
        return None
    try:
        r = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _REACH_PS], capture_output=True, text=True,
                timeout=20, env={**os.environ, "CP_IP": ip, "CP_PORT": str(port), "CP_EXE": program},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        d = json.loads(r.stdout) if r.returncode == 0 else None
        category, enabled, block, allow = d["category"], d["enabled"], d["block"], d["allow"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None
    if not enabled or (allow and not block):
        return None
    if category == "Public":
        return "public"
    return "blocked" if block else "no_rule"
