from pcremote import config


def test_missing_file_defaults(tmp_path):
    assert config.load(tmp_path / "x.json") == config.Config()


def test_partial_file(tmp_path):
    p = tmp_path / "c.json"
    p.write_text('{"port": 9000}')
    c = config.load(p)
    assert c.port == 9000 and c.gain == 1.0


def test_corrupt_defaults(tmp_path):
    p = tmp_path / "c.json"
    p.write_text("{nope")
    assert config.load(p) == config.Config()


def test_appdata_dir_env(tmp_path, monkeypatch):
    d = tmp_path / "home"
    monkeypatch.setenv("PCREMOTE_HOME", str(d))
    assert config.appdata_dir() == d and d.is_dir()


def test_fullscreen_key_lowercased_and_validated(tmp_path):
    p = tmp_path / "c.json"
    p.write_text('{"fullscreen_key": "F11"}')
    assert config.load(p).fullscreen_key == "f11"
    p.write_text('{"fullscreen_key": "bogus"}')
    assert config.load(p).fullscreen_key == "f"
