"""Faixa atual via sessão de mídia do Windows (SMTC). Sem login, sem Spotify Web API."""
import asyncio
import logging
import sys

from agent.errors import Unavailable

log = logging.getLogger("phone_remote.nowplaying")

# GlobalSystemMediaTransportControlsSessionPlaybackStatus
STATUS = {3: "stopped", 4: "playing", 5: "paused"}
KNOWN_APPS = {"chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "spotify": "Spotify", "vlc": "VLC",
              "zunemusic": "Media Player", "mediaplayer": "Media Player", "brave": "Brave", "opera": "Opera",
              "itunes": "iTunes", "musicbee": "MusicBee", "youtubemusic": "YouTube Music"}
TIMEOUT = 3.0


def friendly_app(app_id: str | None) -> str | None:
    """'SpotifyAB.SpotifyMusic_xxx!Spotify' / 'chrome.exe' -> 'Spotify' / 'Chrome'."""
    if not app_id:
        return None
    name = app_id.split("!")[-1] if "!" in app_id else app_id
    if name.lower().endswith(".exe"):
        name = name[:-4]
    name = name.split(".")[-1].split("_")[0].strip()
    if not name:
        return None
    return KNOWN_APPS.get(name.lower(), name[:1].upper() + name[1:])


def _import_winrt():
    try:  # pywinrt (mantido)
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as manager
    except ImportError:
        try:  # winsdk (legado, mesma API)
            from winsdk.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager as manager,
            )
        except ImportError as exc:
            raise Unavailable("Biblioteca de sessão de mídia do Windows (winrt) não instalada.") from exc
    return manager


async def _default_manager():
    return await _import_winrt().request_async()


class NowPlaying:
    def __init__(self, manager_provider=None):
        self._provider = manager_provider or _default_manager

    async def get(self) -> dict:
        """{'supported', 'available', title, artist, app, status}. Nunca levanta por falta de sessão."""
        if self._provider is _default_manager and sys.platform != "win32":
            return {"supported": False, "available": False}
        try:
            return await asyncio.wait_for(self._read(), TIMEOUT)
        except Unavailable:
            return {"supported": False, "available": False}
        except Exception as exc:  # timeout, COMError...
            log.info("Sessão de mídia indisponível: %r", exc)
            return {"supported": True, "available": False}

    async def _read(self) -> dict:
        manager = await self._provider()
        session = manager.get_current_session()
        if session is None:
            return {"supported": True, "available": False}
        props = await session.try_get_media_properties_async()
        playback = session.get_playback_info()
        status = STATUS.get(int(playback.playback_status), "unknown") if playback else "unknown"
        title = (props.title or "").strip() if props else ""
        artist = (props.artist or "").strip() if props else ""
        app = friendly_app(session.source_app_user_model_id)
        return {"supported": True, "available": bool(title or artist), "title": title, "artist": artist,
                "app": app, "status": status}
