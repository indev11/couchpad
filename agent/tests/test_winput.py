from pcremote import protocol
from pcremote.winput import KEY_VK, MEDIA_VK, WinputBackend, build_text_inputs


def test_build_text_inputs_ascii():
    assert len(build_text_inputs("a")) == 2


def test_build_text_inputs_emoji_uses_surrogate_pairs():
    r = build_text_inputs("😀")
    assert len(r) == 4
    assert r[0][0] == 0xD83D and r[2][0] == 0xDE00


def test_build_text_inputs_accented():
    r = build_text_inputs("é")
    assert len(r) == 2 and all(s == 0x00E9 for s, _ in r)


def test_every_protocol_key_has_vk():
    for k in protocol.KEY_NAMES | protocol.MODS:
        assert k in KEY_VK


def test_media_actions_all_mapped():
    for a in protocol.MEDIA:
        assert a in MEDIA_VK or a in ("seek_fwd", "seek_back", "fullscreen")
    assert WinputBackend(fullscreen_key="f")  # constructs without injecting


def test_comma_period_have_vk():
    assert KEY_VK["comma"] == 0xBC and KEY_VK["period"] == 0xBE
