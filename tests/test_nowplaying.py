import asyncio
import sys
from types import SimpleNamespace as NS

import pytest

from agent.services.nowplaying import NowPlaying, friendly_app


@pytest.mark.parametrize("raw,expected", [
    ("Spotify.exe", "Spotify"), ("SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify", "Spotify"),
    ("chrome.exe", "Chrome"), ("MSEdge", "Edge"), ("Microsoft.ZuneMusic_8wekyb3d8bbwe!Microsoft.ZuneMusic", "Media Player"),
    ("meuplayer.exe", "Meuplayer"), ("", None), (None, None),
])

@pytest.mark.skipif(sys.platform == "win32", reason="no Windows o provedor real é suportado")
def test_default_provider_unsupported_off_windows():

def test_friendly_app(raw, expected):
    assert friendly_app(raw) == expected


def make_manager(session):
    async def provider():
        return NS(get_current_session=lambda: session)
    return provider


def make_session(title="Faixa", artist="Artista", status=4, app="Spotify.exe"):
    async def props():
        return NS(title=title, artist=artist)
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


def test_default_provider_unsupported_off_windows():
    assert run(NowPlaying().get()) == {"supported": False, "available": False}


def test_endpoint(client, services):
    assert client.get("/api/nowplaying").json() == {"supported": True, "available": False}
    services.media.playing = {"supported": True, "available": True, "title": "T", "artist": "A", "app": "Spotify",
                              "status": "paused"}
    assert client.get("/api/nowplaying").json()["title"] == "T"
