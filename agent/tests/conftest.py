import pytest


@pytest.fixture(autouse=True)
def _no_browser(monkeypatch, tmp_path_factory):
    monkeypatch.setenv("PCREMOTE_NO_BROWSER", "1")  # tests must never open a real browser
    # nothing may touch the real %APPDATA%\pcremote or Startup folder; tests that need a home set their own
    monkeypatch.setenv("PCREMOTE_HOME", str(tmp_path_factory.mktemp("home")))
    from pcremote import autostart, netinfo
    monkeypatch.setattr(netinfo, "_windows_adapters", lambda *a, **k: None)  # no PowerShell in tests
    startup = tmp_path_factory.mktemp("startup")
    monkeypatch.setattr(autostart, "startup_dir", lambda: startup)
