import ctypes
import ipaddress
import json
import os
import socket
import subprocess
import sys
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
