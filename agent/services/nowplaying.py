"""Faixa atual (e capa do álbum) via sessão de mídia do Windows (SMTC). Sem login, sem Spotify Web API."""
import asyncio
import hashlib
import io
import logging
import sys
from datetime import datetime

from agent.errors import SeekNotSupported, Unavailable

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


TICKS_PER_MS = 10_000        # TimeSpan do Windows: unidades de 100 ns
MAX_SEEK_MS = 86_400_000     # 24 h: limite de sanidade para o pedido do celular


def _to_ms(value) -> int | None:
    """TimeSpan do WinRT (timedelta; ou ticks de 100 ns em bindings antigos) -> milissegundos."""
    if value is None:
        return None
    if hasattr(value, "total_seconds"):
        return int(value.total_seconds() * 1000)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value / TICKS_PER_MS)
    return None


def _seekable(playback) -> bool:
    controls = getattr(playback, "controls", None)
    return bool(getattr(controls, "is_playback_position_enabled", False))


def read_timeline(session, playback, playing: bool, now: datetime | None = None) -> dict | None:
    """Linha do tempo REAL da sessão: {duration_ms, position_ms, seekable}. None se o player não informa
    duração (transmissões ao vivo, players sem suporte): nada é inventado.

    A posição do Windows vale para `last_updated_time`; com a faixa tocando, soma-se o tempo decorrido
    desde então (o player só atualiza a linha do tempo quando algo muda: play, pausa, busca)."""
    getter = getattr(session, "get_timeline_properties", None)
    if getter is None:
        return None
    try:
        tl = getter()
        start, end = _to_ms(tl.start_time) or 0, _to_ms(tl.end_time)
        position = _to_ms(tl.position)
        updated = getattr(tl, "last_updated_time", None)
    except Exception as exc:  # propriedade ausente, COMError...
        log.info("Linha do tempo indisponível: %r", exc)
        return None
    if end is None or position is None or end - start <= 0:
        return None
    duration = end - start
    position -= start
    if playing and isinstance(updated, datetime):
        rate = getattr(playback, "playback_rate", None)
        rate = rate if isinstance(rate, (int, float)) and not isinstance(rate, bool) and rate > 0 else 1.0
        elapsed = ((now or datetime.now(updated.tzinfo)) - updated).total_seconds() * 1000
        if elapsed > 0:
            position += elapsed * rate
    return {"duration_ms": duration, "position_ms": int(max(0, min(position, duration))),
            "seekable": _seekable(playback)}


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
        timeline = read_timeline(session, playback, status == "playing")
        if timeline:
            info["timeline"] = timeline  # ausente = o player não informa duração/posição
        return info

    async def seek(self, position_ms: int) -> int:
        """Muda a posição da faixa atual (ms desde o início). Devolve a posição pedida ao player, já limitada
        à duração. SeekNotSupported: o player não permite. Unavailable: sem sessão ou o player recusou."""
        if self._provider is _default_manager and sys.platform != "win32":
            raise Unavailable("Mudar a posição da música só é possível no Windows.")
        try:
            return await asyncio.wait_for(self._seek(int(position_ms)), TIMEOUT)
        except Unavailable:
            raise
        except Exception as exc:  # timeout, COMError...
            log.info("Não foi possível mudar a posição: %r", exc)
            raise Unavailable("O player não respondeu ao pedido.") from exc

    async def _seek(self, position_ms: int) -> int:
        manager = await self._provider()
        session = manager.get_current_session()
        if session is None:
            raise Unavailable("Nenhuma música tocando.")
        if not _seekable(session.get_playback_info()):
            raise SeekNotSupported("Este player não permite mudar a posição da música.")
        timeline = read_timeline(session, None, False)
        if timeline is None:
            raise SeekNotSupported("Este player não informa a duração da música.")
        start = _to_ms(session.get_timeline_properties().start_time) or 0
        target = max(0, min(position_ms, timeline["duration_ms"], MAX_SEEK_MS))
        if not await session.try_change_playback_position_async((start + target) * TICKS_PER_MS):
            raise Unavailable("O player recusou a mudança de posição.")
        return target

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
