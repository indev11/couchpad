from pcremote import netinfo


def _adapters(monkeypatch, row):
    monkeypatch.setattr(netinfo, "_windows_adapters", lambda run=None: [row] if row else None)
    monkeypatch.setattr(netinfo, "lan_ip", lambda: "10.0.0.5")


def test_wake_info_gives_mac_and_subnet_broadcast(monkeypatch):
    _adapters(monkeypatch, {"ip": "10.0.5.9", "name": "Ethernet", "hw": True, "gw": True,
                            "mac": "aa-bb-cc-00-11-22", "prefix": 22})
    assert netinfo.wake_info() == {"mac": "AA:BB:CC:00:11:22", "broadcast": "10.0.7.255"}


def test_wake_info_is_none_without_a_mac_or_a_real_network(monkeypatch):
    _adapters(monkeypatch, {"ip": "10.0.5.9", "name": "Ethernet", "hw": True, "gw": True, "mac": ""})
    assert netinfo.wake_info() is None
    _adapters(monkeypatch, {"ip": "10.0.5.9", "name": "WireGuard", "mac": "aa-bb-cc-00-11-22"})
    assert netinfo.wake_info() is None
    _adapters(monkeypatch, None)
    monkeypatch.setattr(netinfo, "_adapter_ips", lambda: ["10.0.0.5"])
    assert netinfo.wake_info() is None


def test_without_windows_the_hello_does_not_wait_for_an_address_lookup(monkeypatch):
    monkeypatch.setattr(netinfo, "_windows_adapters", lambda run=None: None)
    monkeypatch.setattr(netinfo, "networks", lambda: (_ for _ in ()).throw(AssertionError("looked up")))
    assert netinfo.wake_info() is None
