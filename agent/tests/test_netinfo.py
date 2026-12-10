import ipaddress
import json
from types import SimpleNamespace

import pytest

from pcremote import netinfo

REAL_ADAPTERS = netinfo._windows_adapters  # conftest replaces it for every test


def test_lan_ip_is_ipv4_string():
    assert isinstance(ipaddress.ip_address(netinfo.lan_ip()), ipaddress.IPv4Address)


def test_hostname_nonempty():
    assert netinfo.hostname()


@pytest.mark.parametrize("category,enabled,block,allow,want", [
    ("Private", True, False, True, None),
    ("Private", True, False, False, "no_rule"),
    ("Private", True, True, True, "blocked"),  # a Block rule wins over Allow
    ("Public", True, False, False, "public"),
    ("Public", True, True, False, "public"),   # switching to Private comes first
    ("Public", True, False, True, None),
    ("Public", False, True, False, None),      # firewall off for this profile
])
def test_reachability_classifies(category, enabled, block, allow, want):
    out = json.dumps(dict(category=category, enabled=enabled, block=block, allow=allow))
    seen = {}

    def run(cmd, **kw):
        seen.update(cmd=cmd, env=kw["env"])
        return SimpleNamespace(returncode=0, stdout=out)

    assert netinfo.reachability("192.168.1.5", 8765, program="C:\\x'y\\Couchpad.exe", run=run) == want
    assert "x'y" not in " ".join(seen["cmd"])  # values travel in the environment, never in the script text
    assert (seen["env"]["CP_IP"], seen["env"]["CP_PORT"]) == ("192.168.1.5", "8765")


@pytest.mark.parametrize("result", [SimpleNamespace(returncode=1, stdout=""), SimpleNamespace(returncode=0, stdout="junk"),
                                    SimpleNamespace(returncode=0, stdout="[]"), FileNotFoundError()])
def test_reachability_unknown_stays_quiet(result):
    def run(cmd, **kw):
        if isinstance(result, Exception):
            raise result
        return result

    assert netinfo.reachability("192.168.1.5", 8765, program="C:\\c.exe", run=run) is None


def test_reachability_without_a_program_path_does_nothing():
    assert netinfo.reachability("192.168.1.5", 8765, program=None, run=None) is None


def test_firewall_hint_for_a_program_replaces_its_rules():
    cmd = netinfo.firewall_hint(8765, "C:\\A B\\Couchpad.exe")
    assert cmd == ('netsh advfirewall firewall delete rule name=all dir=in program="C:\\A B\\Couchpad.exe" & '
                   'netsh advfirewall firewall add rule name="Couchpad" dir=in action=allow '
                   'program="C:\\A B\\Couchpad.exe" profile=private enable=yes')


def test_firewall_hint_has_exact_command():
    assert netinfo.firewall_hint(9000) == (
        'netsh advfirewall firewall add rule name="Couchpad" dir=in action=allow protocol=TCP localport=9000'
    )


def test_lan_addresses_default_route_first_and_filtered(monkeypatch):
    monkeypatch.setattr(netinfo, "lan_ip", lambda: "192.168.1.20")
    monkeypatch.setattr(netinfo, "_adapter_ips", lambda: [
        "172.29.64.1", "169.254.10.2", "127.0.0.1", "8.8.8.8", "192.168.1.20", "10.8.0.5", "not-an-ip"])
    assert netinfo.lan_addresses() == ["192.168.1.20", "172.29.64.1", "10.8.0.5"]


def test_lan_addresses_drops_default_when_offline(monkeypatch):
    monkeypatch.setattr(netinfo, "lan_ip", lambda: "127.0.0.1")
    monkeypatch.setattr(netinfo, "_adapter_ips", lambda: ["169.254.1.1"])
    assert netinfo.lan_addresses() == []


def test_lan_addresses_real_machine_has_only_private_non_link_local():
    for ip in netinfo.lan_addresses():
        a = ipaddress.IPv4Address(ip)
        assert (a.is_private or a in netinfo.CGNAT) and not a.is_link_local and not a.is_loopback  # CGNAT: Tailscale


def test_real_lan_ranks_above_vpn_virtual_and_tailscale(monkeypatch):
    rows = [{"ip": "10.64.0.2", "name": "Mullvad", "desc": "Mullvad Tunnel", "hw": False, "gw": True},
            {"ip": "100.101.102.103", "name": "Tailscale", "desc": "Tailscale Tunnel", "hw": False, "gw": False},
            {"ip": "172.29.64.1", "name": "vEthernet (WSL)", "desc": "Hyper-V Virtual", "hw": False, "gw": False},
            {"ip": "169.254.3.4", "name": "Bluetooth", "desc": "", "hw": True, "gw": False},
            {"ip": "192.168.1.20", "name": "Ethernet", "desc": "Realtek", "hw": True, "gw": True}]
    monkeypatch.setattr(netinfo, "_windows_adapters", lambda *a, **k: rows)
    assert [(n["ip"], n["kind"]) for n in netinfo.networks()] == [
        ("192.168.1.20", "lan"), ("172.29.64.1", "virtual"), ("100.101.102.103", "tailscale"), ("10.64.0.2", "vpn")]
    assert netinfo.lan_addresses()[0] == "192.168.1.20"


def test_windows_is_asked_again_only_when_the_addresses_change_or_after_a_while(monkeypatch):
    now, ip, calls = [1000.0], ["192.168.1.20"], []
    monkeypatch.setattr(netinfo.sys, "platform", "win32")
    monkeypatch.setattr(netinfo.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(netinfo, "lan_ip", lambda: ip[0])
    monkeypatch.setattr(netinfo, "_adapter_ips", lambda: [ip[0]])
    monkeypatch.setattr(netinfo, "_CACHE", {"at": 0.0, "key": None, "rows": None})

    def run(*a, **k):
        calls.append(ip[0])
        return SimpleNamespace(stdout=json.dumps({"ip": ip[0], "name": "Wi-Fi"}))

    assert REAL_ADAPTERS(run)[0]["ip"] == "192.168.1.20"
    now[0] += 599
    REAL_ADAPTERS(run)
    assert len(calls) == 1  # same addresses: remembered
    ip[0] = "192.168.1.30"
    assert REAL_ADAPTERS(run)[0]["ip"] == "192.168.1.30"  # moved: asked at once
    now[0] += 600
    REAL_ADAPTERS(run)
    assert len(calls) == 3

    broken = []
    ip[0] = "10.0.0.7"
    assert REAL_ADAPTERS(lambda *a, **k: broken.append(1) or SimpleNamespace(stdout="nope")) is None
    assert REAL_ADAPTERS(run) is None and broken == [1]  # a failure is not retried on every call


def test_a_tethered_iphone_comes_after_the_home_network(monkeypatch):
    rows = [{"ip": "172.20.10.3", "name": "Ethernet 2", "hw": True, "gw": True},
            {"ip": "192.168.1.5", "name": "Ethernet", "hw": True, "gw": True}]
    monkeypatch.setattr(netinfo, "_windows_adapters", lambda: rows)
    assert netinfo.lan_addresses() == ["192.168.1.5", "172.20.10.3"]
    monkeypatch.setattr(netinfo, "_windows_adapters", lambda: rows[:1])
    assert netinfo.lan_addresses() == ["172.20.10.3"]  # still offered when it is the only way
