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
