import asyncio
import io
import sys
from types import SimpleNamespace as NS

import pytest

from agent.services.nowplaying import COVER_MAX_SIDE, COVER_REREADS, NowPlaying, friendly_app, prepare_cover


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
