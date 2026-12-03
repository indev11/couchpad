import ipaddress
import subprocess
from types import SimpleNamespace

from pcremote import netinfo


def test_lan_ip_is_ipv4_string():
    assert isinstance(ipaddress.ip_address(netinfo.lan_ip()), ipaddress.IPv4Address)


def test_hostname_nonempty():
    assert netinfo.hostname()


def test_firewall_rule_present_and_missing():
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return SimpleNamespace(returncode=0)

    assert netinfo.ensure_firewall_rule(8765, run=run) is True
    assert calls[0] == ["netsh", "advfirewall", "firewall", "show", "rule", "name=PC Remote"]
    assert netinfo.ensure_firewall_rule(8765, run=lambda c, **kw: SimpleNamespace(returncode=1)) is False


def test_firewall_netsh_unavailable_is_false():
    def run(cmd, **kw):
        raise FileNotFoundError

    assert netinfo.ensure_firewall_rule(8765, run=run) is False


def test_firewall_hint_has_exact_command():
    assert netinfo.firewall_hint(9000) == (
        'netsh advfirewall firewall add rule name="PC Remote" dir=in action=allow protocol=TCP localport=9000'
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
        assert a.is_private and not a.is_link_local and not a.is_loopback
