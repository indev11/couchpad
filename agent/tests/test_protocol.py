import json

from pcremote.protocol import parse


def j(**kw):
    return json.dumps(kw)


def test_move_valid():
    c = parse(j(t="move", dx=1.5, dy=-2))
    assert c.kind == "move" and c.args == {"dx": 1.5, "dy": -2}


def test_move_clamped():
    assert parse(j(t="move", dx=9999, dy=0)).args["dx"] == 2000


def test_key_defaults_and_validation():
    assert parse(j(t="key", key="a")).args == {"key": "a", "mods": []}
    assert parse(j(t="key", key="f5", mods=["ctrl"])).args["mods"] == ["ctrl"]
    assert parse(j(t="key", key="bogus")) is None
    assert parse(j(t="key", key="a", mods=["meta"])) is None


def test_other_valid():
    assert parse(j(t="button", button="left", state="down")).kind == "button"
    assert parse(j(t="click", button="right")).kind == "click"
    assert parse(j(t="scroll", dy=3)).kind == "scroll"
    assert parse(j(t="text", s="hi")).args == {"s": "hi"}
    assert parse(j(t="media", action="mute")).kind == "media"


def test_invalid():
    assert parse(j(t="nope")) is None
    assert parse("not json") is None
    assert parse("[1]") is None
    assert parse(j(t="button", button="left", state="sideways")) is None
    assert parse(j(t="text", s="x" * 501)) is None
    assert parse(j(t="media", action="explode")) is None
    assert parse(j(t="move", dx="a", dy=0)) is None


def test_parse_accepts_comma_and_period_keys():
    for k in ("comma", "period"):
        assert parse(json.dumps({"t": "key", "key": k})) is not None
    assert parse(json.dumps({"t": "key", "key": "semicolon"})) is None
