"""Faixa atual (e capa do álbum) via sessão de mídia do Windows (SMTC). Sem login, sem Spotify Web API."""
import asyncio
import hashlib
import io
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
COVER_TIMEOUT = 1.5     # s: a capa nunca pode atrasar título/artista (o painel consulta a cada 3 s)
COVER_MAX_BYTES = 8_000_000
COVER_MAX_SIDE = 512    # px: o painel mostra ~72 px; 512 cobre telas 3x e mantém o JPEG leve no Wi-Fi
COVER_REREADS = 3       # o Windows às vezes entrega a capa da faixa anterior por um instante: relê 3 vezes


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


async def _winrt_read_thumbnail(ref) -> bytes | None:
    """Bytes da capa (IRandomAccessStreamReference) da sessão de mídia; None se vazia."""
    try:
        from winrt.windows.storage.streams import DataReader
    except ImportError:
        try:
            from winsdk.windows.storage.streams import DataReader
        except ImportError as exc:
            raise Unavailable("Biblioteca de capas do Windows (winrt) não instalada.") from exc
    stream = await ref.open_read_async()
    try:
        size = int(stream.size)
        if not 0 < size <= COVER_MAX_BYTES:
            return None
        reader = DataReader(stream)
        try:
            await reader.load_async(size)
            buf = bytearray(size)
            reader.read_bytes(buf)
            return bytes(buf)
        finally:
            reader.close()
    finally:
        stream.close()


def prepare_cover(data: bytes) -> tuple[bytes, str] | None:
    """Reduz a capa a COVER_MAX_SIDE px e a entrega como JPEG; None se não for uma imagem válida."""
    from PIL import Image

    try:
        with Image.open(io.BytesIO(data)) as img:
            img = img.convert("RGB")
            img.thumbnail((COVER_MAX_SIDE, COVER_MAX_SIDE), Image.LANCZOS)
            out = io.BytesIO()
            img.save(out, "JPEG", quality=86, optimize=True)
            return out.getvalue(), "image/jpeg"
    except Exception as exc:
        log.info("Capa ignorada (imagem inválida): %r", exc)
        return None


class NowPlaying:
    def __init__(self, manager_provider=None, thumbnail_reader=None):
        self._provider = manager_provider or _default_manager
        self._read_thumbnail = thumbnail_reader or _winrt_read_thumbnail
        self._track: str | None = None   # faixa a que a capa abaixo pertence
        self._reads = 0                  # quantas vezes a capa desta faixa já foi lida
        self._cover: tuple[str, bytes, str] | None = None  # (id, bytes, mime)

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
            self._forget()
            return {"supported": True, "available": False}
        props = await session.try_get_media_properties_async()
        playback = session.get_playback_info()
        status = STATUS.get(int(playback.playback_status), "unknown") if playback else "unknown"
        title = (props.title or "").strip() if props else ""
        artist = (props.artist or "").strip() if props else ""
        app = friendly_app(session.source_app_user_model_id)
        info = {"supported": True, "available": bool(title or artist), "title": title, "artist": artist,
                "app": app, "status": status}
        if not info["available"]:
            self._forget()
            return info
        cover = await self._cover_for(props, f"{app}|{title}|{artist}")
        if cover:
            info["cover"] = cover  # id da capa: o painel só a baixa quando muda
        return info

    def _forget(self) -> None:
        self._track, self._reads, self._cover = None, 0, None

    async def _cover_for(self, props, track: str) -> str | None:
        """Id da capa da faixa atual (None se não houver). Mantém só a última capa em memória."""
        if track != self._track:
            self._track, self._reads, self._cover = track, 0, None
        if self._cover is None or self._reads < COVER_REREADS:
            self._reads += 1
            ref = getattr(props, "thumbnail", None)
            data = None
            if ref is not None:
                try:
                    data = await asyncio.wait_for(self._read_thumbnail(ref), COVER_TIMEOUT)
                except Unavailable:
                    pass
                except Exception as exc:  # timeout, COMError... a faixa continua sendo exibida, sem capa
                    log.info("Capa indisponível: %r", exc)
            prepared = prepare_cover(data) if data else None
            if prepared:
                self._cover = (hashlib.sha1(prepared[0]).hexdigest()[:12], *prepared)
        return self._cover[0] if self._cover else None

    def cover(self) -> tuple[bytes, str] | None:
        """(bytes, mime) da capa da faixa atual, já lida pela última consulta de /nowplaying."""
        return (self._cover[1], self._cover[2]) if self._cover else None
