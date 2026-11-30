"""Brilho da tela (screen_brightness_control). Consultas WMI/DDC são lentas: cache curto."""
import logging
import time

from agent.errors import Unavailable

log = logging.getLogger("phone_remote.display")

TTL = 5.0


class WindowsDisplay:
    def __init__(self):
        self._value: int | None = None
        self._at = -1e9

    def get(self) -> int | None:
        """Brilho atual (0-100) ou None se a tela não permite controle."""
        now = time.monotonic()
        if now - self._at < TTL:
            return self._value
        value = None
        try:
            import screen_brightness_control as sbc
            values = [v for v in sbc.get_brightness() if isinstance(v, int)]
            value = values[0] if values else None
        except Exception as exc:
            log.info("Brilho indisponível: %s", exc)
        self._value, self._at = value, now
        return value

    def set(self, level: int) -> int:
        level = max(0, min(100, level))
        if self.get() is None:
            raise Unavailable("Este monitor não permite controle de brilho.")
        try:
            import screen_brightness_control as sbc
            sbc.set_brightness(level)
        except Exception as exc:
            log.warning("Falha ao definir brilho: %s", exc)
            raise Unavailable("Este monitor não permite controle de brilho.") from exc
        self._value, self._at = level, time.monotonic()
        return level
