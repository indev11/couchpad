import io

from pcremote import qr


def test_pairing_url():
    assert qr.pairing_url("192.168.1.5", 8765, "123456") == "http://192.168.1.5:8765/#pin=123456"


def test_print_qr_utf8_and_cp1252_fallback(monkeypatch):
    url = qr.pairing_url("192.168.1.5", 8765, "123456")
    lines = []
    monkeypatch.setattr("sys.stdout", io.TextIOWrapper(io.BytesIO(), encoding="utf-8"))
    assert qr.print_qr(url, lines.append) and "▀" in lines[0] + "▀"
    lines.clear()
    monkeypatch.setattr("sys.stdout", io.TextIOWrapper(io.BytesIO(), encoding="cp1252"))
    assert qr.print_qr(url, lines.append) is False and lines == []
