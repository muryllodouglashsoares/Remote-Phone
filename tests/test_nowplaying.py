import asyncio
import io
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

import pytest

from agent.errors import SeekNotSupported, Unavailable
from agent.services.nowplaying import (
    COVER_MAX_SIDE,
    COVER_REREADS,
    NowPlaying,
    _default_manager,
    friendly_app,
    prepare_cover,
    read_timeline,
)


@pytest.mark.parametrize("raw,expected", [
    ("Spotify.exe", "Spotify"), ("SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify", "Spotify"),
    ("chrome.exe", "Chrome"), ("MSEdge", "Edge"), ("Microsoft.ZuneMusic_8wekyb3d8bbwe!Microsoft.ZuneMusic", "Media Player"),
    ("meuplayer.exe", "Meuplayer"), ("", None), (None, None),
])
def test_friendly_app(raw, expected):
    assert friendly_app(raw) == expected


def make_manager(session):
    async def provider():
        return NS(get_current_session=lambda: session)
    return provider


def make_session(title="Faixa", artist="Artista", status=4, app="Spotify.exe", thumbnail=None):
    async def props():
        return NS(title=title, artist=artist, thumbnail=thumbnail)
    return NS(try_get_media_properties_async=props, get_playback_info=lambda: NS(playback_status=status),
              source_app_user_model_id=app)


def run(coro):
    return asyncio.run(coro)


def test_reads_track_info():
    info = run(NowPlaying(make_manager(make_session())).get())
    assert info == {"supported": True, "available": True, "title": "Faixa", "artist": "Artista",
                    "app": "Spotify", "status": "playing"}


@pytest.mark.parametrize("code,name", [(5, "paused"), (3, "stopped"), (2, "unknown")])
def test_playback_status_mapping(code, name):
    assert run(NowPlaying(make_manager(make_session(status=code))).get())["status"] == name


def test_no_session_is_empty_state_not_error():
    assert run(NowPlaying(make_manager(None)).get()) == {"supported": True, "available": False}


def test_session_without_metadata_is_unavailable():
    assert run(NowPlaying(make_manager(make_session(title="", artist=""))).get())["available"] is False


def test_errors_are_swallowed():
    async def boom():
        raise OSError("COM falhou")
    assert run(NowPlaying(boom).get()) == {"supported": True, "available": False}


def test_missing_library_marks_unsupported():
    from agent.errors import Unavailable

    async def missing():
        raise Unavailable("sem winrt")
    assert run(NowPlaying(missing).get()) == {"supported": False, "available": False}


@pytest.mark.skipif(sys.platform == "win32", reason="no Windows o provedor real é suportado")
def test_default_provider_unsupported_off_windows():
    assert run(NowPlaying().get()) == {"supported": False, "available": False}


def test_endpoint(client, services):
    assert client.get("/api/nowplaying").json() == {"supported": True, "available": False}
    services.media.playing = {"supported": True, "available": True, "title": "T", "artist": "A", "app": "Spotify",
                              "status": "paused"}
    assert client.get("/api/nowplaying").json()["title"] == "T"


# ---------- capa do álbum ----------
def image_bytes(size=(900, 900), color=(200, 30, 40), fmt="PNG"):
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, fmt)
    return out.getvalue()


class Cover:
    """Leitor de capa falso: devolve, em ordem, os conteúdos dados (o último se repete)."""

    def __init__(self, *payloads):
        self.payloads, self.calls = list(payloads), 0

    async def __call__(self, ref):
        self.calls += 1
        item = self.payloads[min(self.calls - 1, len(self.payloads) - 1)]
        if isinstance(item, Exception):
            raise item
        return item


def now(session, reader):
    np = NowPlaying(make_manager(session), thumbnail_reader=reader)
    return np, lambda: run(np.get())


def test_cover_is_reported_resized_and_served_as_jpeg():
    np, get = now(make_session(thumbnail=object()), Cover(image_bytes()))
    info = get()
    assert info["cover"] and len(info["cover"]) == 12
    data, mime = np.cover()
    from PIL import Image
    img = Image.open(io.BytesIO(data))
    assert mime == "image/jpeg" and img.format == "JPEG" and max(img.size) == COVER_MAX_SIDE


def test_cover_id_is_stable_for_same_art_and_changes_with_new_art():
    first = now(make_session(thumbnail=object()), Cover(image_bytes(color=(1, 2, 3))))[1]()["cover"]
    again = now(make_session(thumbnail=object()), Cover(image_bytes(color=(1, 2, 3))))[1]()["cover"]
    other = now(make_session(thumbnail=object()), Cover(image_bytes(color=(90, 90, 200))))[1]()["cover"]
    assert first == again and first != other


def test_no_thumbnail_means_no_cover_key_and_no_cover():
    np, get = now(make_session(thumbnail=None), Cover(image_bytes()))
    assert "cover" not in get() and np.cover() is None


def test_unreadable_or_invalid_cover_never_breaks_the_track_info():
    for payload in (OSError("COM"), b"isto nao e imagem", None, asyncio.TimeoutError()):
        np, get = now(make_session(thumbnail=object()), Cover(payload))
        info = get()
        assert info["available"] is True and info["title"] == "Faixa" and "cover" not in info and np.cover() is None


def test_missing_winrt_streams_library_is_silent():
    from agent.errors import Unavailable
    np, get = now(make_session(thumbnail=object()), Cover(Unavailable("sem winrt")))
    assert get()["available"] is True and np.cover() is None


def test_cover_is_read_only_a_few_times_per_track():
    reader = Cover(image_bytes())
    np, get = now(make_session(thumbnail=object()), reader)
    for _ in range(COVER_REREADS + 4):
        get()
    assert reader.calls == COVER_REREADS  # depois disso, usa a capa guardada (sem reabrir o fluxo a cada 3 s)


def test_stale_cover_of_previous_track_is_replaced_on_the_next_reads():
    stale, fresh = image_bytes(color=(10, 10, 10)), image_bytes(color=(250, 250, 250))
    reader = Cover(stale, fresh)
    np, get = now(make_session(thumbnail=object()), reader)
    first, second = get()["cover"], get()["cover"]
    assert first != second


def test_new_track_drops_the_old_cover_immediately():
    sessions = [make_session(title="A", thumbnail=object()), make_session(title="B", thumbnail=None)]
    holder = {"s": sessions[0]}

    async def provider():
        return NS(get_current_session=lambda: holder["s"])
    np = NowPlaying(provider, thumbnail_reader=Cover(image_bytes()))
    assert "cover" in run(np.get())
    holder["s"] = sessions[1]
    assert "cover" not in run(np.get()) and np.cover() is None


def test_cover_cleared_when_nothing_is_playing():
    holder = {"s": make_session(thumbnail=object())}

    async def provider():
        return NS(get_current_session=lambda: holder["s"])
    np = NowPlaying(provider, thumbnail_reader=Cover(image_bytes()))
    run(np.get())
    holder["s"] = None
    run(np.get())
    assert np.cover() is None


def test_prepare_cover_rejects_garbage_and_keeps_small_art_small():
    assert prepare_cover(b"lixo") is None
    data, mime = prepare_cover(image_bytes(size=(64, 64)))
    from PIL import Image
    assert Image.open(io.BytesIO(data)).size == (64, 64) and mime == "image/jpeg"


def test_cover_endpoint(client, services):
    assert client.get("/api/nowplaying/cover").status_code == 404
    services.media.cover_data = (b"\xff\xd8jpeg", "image/jpeg")
    res = client.get("/api/nowplaying/cover")
    assert res.status_code == 200 and res.content == b"\xff\xd8jpeg"
    assert res.headers["content-type"] == "image/jpeg" and res.headers["cache-control"] == "no-store"


def test_cover_endpoint_requires_token(anon):
    assert anon.get("/api/nowplaying/cover").status_code == 401


# ---------- linha do tempo (barra de progresso) e busca de posição ----------
T0 = datetime(2026, 12, 3, 12, 0, 0, tzinfo=timezone.utc)


def timeline(start=0, end=240, position=84, updated=T0):
    sec = lambda n: timedelta(seconds=n)  # noqa: E731
    return NS(start_time=sec(start), end_time=sec(end), position=sec(position), last_updated_time=updated,
              min_seek_time=sec(start), max_seek_time=sec(end))


def with_timeline(tl, seekable=True, status=4, changed=None, **kw):
    """Sessão de mídia com linha do tempo; `changed` registra os pedidos de mudança de posição (em ticks)."""
    session = make_session(status=status, **kw)
    session.get_playback_info = lambda: NS(playback_status=status, controls=NS(is_playback_position_enabled=seekable))
    session.get_timeline_properties = lambda: tl
    calls = changed if changed is not None else []

    async def change(ticks):
        calls.append(ticks)
        return True
    session.try_change_playback_position_async = change
    return session


def test_timeline_is_reported_with_real_duration_and_position():
    session = with_timeline(timeline(position=84), status=5)   # pausado: a posição não anda
    info = run(NowPlaying(make_manager(session)).get())
    assert info["timeline"] == {"duration_ms": 240_000, "position_ms": 84_000, "seekable": True}


def test_position_advances_with_the_clock_only_while_playing():
    playing = with_timeline(timeline(position=84), status=4)
    now = T0 + timedelta(seconds=10)
    assert read_timeline(playing, playing.get_playback_info(), True, now)["position_ms"] == 94_000
    assert read_timeline(playing, playing.get_playback_info(), False, now)["position_ms"] == 84_000


def test_position_never_exceeds_the_duration_or_goes_negative():
    s = with_timeline(timeline(position=235))
    assert read_timeline(s, s.get_playback_info(), True, T0 + timedelta(seconds=60))["position_ms"] == 240_000
    s = with_timeline(timeline(position=0, updated=T0 + timedelta(seconds=30)))   # relógio levemente atrasado
    assert read_timeline(s, s.get_playback_info(), True, T0)["position_ms"] == 0


def test_timeline_is_relative_to_the_start_time():
    s = with_timeline(timeline(start=10, end=250, position=94), status=5)
    assert read_timeline(s, s.get_playback_info(), False)["position_ms"] == 84_000
    assert read_timeline(s, s.get_playback_info(), False)["duration_ms"] == 240_000


def test_session_without_timeline_has_no_timeline_key():
    info = run(NowPlaying(make_manager(make_session())).get())   # sessão sem get_timeline_properties
    assert "timeline" not in info and info["available"] is True


@pytest.mark.parametrize("tl", [timeline(end=0, position=0), timeline(start=5, end=5), timeline(end=-1)])
def test_unknown_duration_means_no_timeline(tl):
    """Transmissões ao vivo e players sem duração: nada de barra inventada."""
    s = with_timeline(tl)
    assert "timeline" not in run(NowPlaying(make_manager(s)).get())


def test_timeline_read_failure_does_not_break_the_track_info():
    session = make_session()

    def boom():
        raise OSError("COM falhou")
    session.get_timeline_properties = boom
    info = run(NowPlaying(make_manager(session)).get())
    assert info["title"] == "Faixa" and "timeline" not in info


def test_seekable_reflects_the_player_capability():
    s = with_timeline(timeline(), seekable=False)
    assert read_timeline(s, s.get_playback_info(), False)["seekable"] is False


def test_seek_sends_the_position_in_100ns_ticks():
    calls = []
    session = with_timeline(timeline(), changed=calls)
    assert run(NowPlaying(make_manager(session)).seek(90_500)) == 90_500
    assert calls == [90_500 * 10_000]


def test_seek_is_clamped_to_the_track():
    calls = []
    session = with_timeline(timeline(start=10, end=250), changed=calls)
    assert run(NowPlaying(make_manager(session)).seek(9_999_999)) == 240_000
    assert calls == [250 * 10_000_000]   # início + duração = fim da faixa


def test_seek_refused_when_the_player_does_not_support_it():
    calls = []
    session = with_timeline(timeline(), seekable=False, changed=calls)
    with pytest.raises(SeekNotSupported):
        run(NowPlaying(make_manager(session)).seek(1000))
    assert calls == []


def test_seek_refused_without_duration():
    session = with_timeline(timeline(end=0, position=0))
    with pytest.raises(SeekNotSupported):
        run(NowPlaying(make_manager(session)).seek(1000))


def test_seek_without_session_or_when_player_declines():
    with pytest.raises(Unavailable):
        run(NowPlaying(make_manager(None)).seek(1000))
    session = with_timeline(timeline())

    async def decline(ticks):
        return False
    session.try_change_playback_position_async = decline
    with pytest.raises(Unavailable):
        run(NowPlaying(make_manager(session)).seek(1000))


def test_seek_failure_becomes_unavailable():
    async def boom():
        raise OSError("COM falhou")
    with pytest.raises(Unavailable):
        run(NowPlaying(boom).seek(1000))


def test_seek_off_windows_is_unavailable(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert NowPlaying()._provider is _default_manager
    with pytest.raises(Unavailable):
        run(NowPlaying().seek(1000))


# ---------- rotas ----------
def test_seek_endpoint(client, services):
    res = client.post("/api/nowplaying/seek", json={"position_ms": 61_000})
    assert res.status_code == 200 and res.json() == {"position_ms": 61_000} and services.media.seeked == [61_000]


@pytest.mark.parametrize("body", [{}, {"position_ms": -1}, {"position_ms": "10"}, {"position_ms": 1.5}, {"position_ms": 10**12}])
def test_seek_endpoint_validates_the_position(client, services, body):
    assert client.post("/api/nowplaying/seek", json=body).status_code == 422
    assert not getattr(services.media, "seeked", [])


def test_seek_endpoint_maps_player_limits(client, services):
    services.media.seek_error = SeekNotSupported("Este player não permite mudar a posição da música.")
    res = client.post("/api/nowplaying/seek", json={"position_ms": 1000})
    assert res.status_code == 409 and "não permite" in res.json()["detail"]
    services.media.seek_error = Unavailable("Nenhuma música tocando.")
    assert client.post("/api/nowplaying/seek", json={"position_ms": 1000}).status_code == 503


def test_seek_endpoint_requires_token(anon):
    assert anon.post("/api/nowplaying/seek", json={"position_ms": 1000}).status_code == 401


def test_nowplaying_endpoint_passes_the_timeline_through_and_links_the_player_app(client, services):
    services.media.playing = {"supported": True, "available": True, "title": "T", "artist": "A", "app": "Visual Studio Code",
                              "status": "playing", "timeline": {"duration_ms": 1000, "position_ms": 10, "seekable": False}}
    body = client.get("/api/nowplaying").json()
    assert body["timeline"]["seekable"] is False and body["app_id"] == "k-code"


def test_nowplaying_endpoint_without_a_known_player_app_has_no_app_id(client, services):
    services.media.playing = {"supported": True, "available": True, "title": "T", "artist": "A", "app": "Meuplayer", "status": "paused"}
    assert "app_id" not in client.get("/api/nowplaying").json()
    services.media.playing = {"supported": True, "available": False}
    assert client.get("/api/nowplaying").json() == {"supported": True, "available": False}


def test_match_player_app():
    from agent.api import match_player_app
    entries = [{"key": "a", "name": "Google Chrome"}, {"key": "b", "name": "Microsoft Edge"}, {"key": "c", "name": "Spotify"},
               {"key": "d", "name": "Chrome Remote Desktop"}, {"key": "e", "name": "Edgenuity"}]
    assert match_player_app(entries, "Chrome")["key"] == "a"          # o nome mais curto
    assert match_player_app(entries, "edge")["key"] == "b"            # palavra inteira: "Edgenuity" não conta
    assert match_player_app(entries, "SPOTIFY")["key"] == "c"
    assert match_player_app(entries, "Meuplayer") is None and match_player_app(entries, None) is None
    assert match_player_app(entries, "C++") is None                   # caracteres especiais não quebram a busca
