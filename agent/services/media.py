"""Controle de mídia por teclas do sistema (vale para qualquer player) + faixa atual."""
from agent.services.keys import press_key
from agent.services.nowplaying import NowPlaying

MEDIA_KEYS = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1}


class MediaKeys:
    def __init__(self):
        self._now = NowPlaying()

    def press(self, action: str) -> None:
        press_key(MEDIA_KEYS[action])

    async def now_playing(self) -> dict:
        return await self._now.get()

    async def seek(self, position_ms: int) -> int:
        return await self._now.seek(position_ms)

    def cover(self) -> tuple[bytes, str] | None:
        return self._now.cover()
