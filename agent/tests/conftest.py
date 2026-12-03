import pytest


@pytest.fixture(autouse=True)
def _no_browser(monkeypatch):
    monkeypatch.setenv("PCREMOTE_NO_BROWSER", "1")  # tests must never open a real browser
