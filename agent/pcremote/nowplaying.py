"""Current media session from Windows System Media Transport Controls (what the volume flyout shows)."""
import asyncio
import datetime as dt
import logging

log = logging.getLogger("pcremote")
MAX_STR = 200
PLAYING = 4  # GlobalSystemMediaTransportControlsSessionPlaybackStatus.PLAYING


def _s(v) -> str:
    return "".join(c for c in str(v or "") if c.isprintable())[:MAX_STR]


def _secs(v):
    return round(float(v), 1) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and v >= 0 else None


def shape(raw) -> dict | None:
    """Raw reader dict -> the wire reply (without "t"), or None for no session. Strings capped, position clamped to duration."""
    if not isinstance(raw, dict):
        return None
    title, artist = _s(raw.get("title")), _s(raw.get("artist"))
    if not title and not artist:
        return None
    pos, dur = _secs(raw.get("pos")), _secs(raw.get("dur"))
    if not dur:
        pos = dur = None
    elif pos is not None:
        pos = min(pos, dur)
    return {"title": title, "artist": artist, "app": _s(raw.get("app")), "playing": raw.get("playing") is True,
            "pos": pos, "dur": dur}


async def _read_winrt():
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Mgr
    s = (await Mgr.request_async()).get_current_session()
    if s is None:
        return None
    props = await s.try_get_media_properties_async()
    tl, playing = s.get_timeline_properties(), int(s.get_playback_info().playback_status) == PLAYING
    pos = (tl.position - tl.start_time).total_seconds()
    dur = (tl.end_time - tl.start_time).total_seconds()
    if playing and tl.last_updated_time.year > 1601:  # position is a snapshot taken at last_updated_time
        pos += max(0.0, (dt.datetime.now(dt.timezone.utc) - tl.last_updated_time).total_seconds())
    return {"title": props.title, "artist": props.artist, "app": s.source_app_user_model_id,
            "playing": playing, "pos": pos, "dur": dur}


class NowPlaying:
    """get() is blocking (run it in an executor). `reader` is an injectable () -> raw dict | None for tests."""

    def __init__(self, reader=None):
        self.reader = reader or (lambda: asyncio.run(asyncio.wait_for(_read_winrt(), 3)))

    def get(self) -> dict | None:
        try:
            return shape(self.reader())
        except Exception:  # no winrt package, no session manager, timeout: all mean "nothing to show"
            log.debug("nowplaying unavailable", exc_info=True)
            return None
