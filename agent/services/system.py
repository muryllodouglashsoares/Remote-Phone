"""Bateria e ações do sistema (bloquear, suspender, capturar tela, desligar, reiniciar)."""
import ctypes
import io
import logging
import subprocess
import sys
import threading

import psutil

from agent.errors import Unavailable

log = logging.getLogger("phone_remote.system")

SCREENSHOT_MAX_WIDTH = 1600
CREATE_NO_WINDOW = 0x08000000


def _require_windows() -> None:
    if sys.platform != "win32":
        raise Unavailable("Disponível apenas no Windows.")


class SystemService:
    def battery(self) -> dict | None:
        try:
            b = psutil.sensors_battery()
        except Exception:
            return None
        return {"percent": round(b.percent), "charging": bool(b.power_plugged)} if b else None

    def lock(self) -> None:
        _require_windows()
        if not ctypes.windll.user32.LockWorkStation():
            raise Unavailable("Não foi possível bloquear o notebook.")

    def sleep(self) -> None:
        """Suspende após 1 s, para a resposta HTTP chegar ao celular antes."""
        _require_windows()
        threading.Timer(1.0, self._suspend).start()

    @staticmethod
    def _suspend() -> None:
        try:
            ctypes.windll.powrprof.SetSuspendState(False, False, False)  # False = suspender (não hibernar)
        except Exception as exc:
            log.warning("Falha ao suspender: %s", exc)

    def screenshot(self) -> bytes:
        """PNG de todas as telas, ficando só na memória (nada é salvo em disco nem enviado a terceiros)."""
        _require_windows()
        try:
            from PIL import ImageGrab
            img = ImageGrab.grab(all_screens=True)
            if img.width > SCREENSHOT_MAX_WIDTH:
                img = img.resize((SCREENSHOT_MAX_WIDTH, round(img.height * SCREENSHOT_MAX_WIDTH / img.width)))
            out = io.BytesIO()
            img.convert("RGB").save(out, "PNG", optimize=True)
            return out.getvalue()
        except Exception as exc:
            log.warning("Falha ao capturar a tela: %s", exc)
            raise Unavailable("Não foi possível capturar a tela (a sessão pode estar bloqueada).") from exc

    def power(self, action: str, delay: int = 10) -> int:
        """Agenda desligar/reiniciar com contagem regressiva (cancelável). Devolve os segundos."""
        _require_windows()
        flag = {"shutdown": "/s", "restart": "/r"}[action]
        try:
            subprocess.run(["shutdown", flag, "/t", str(delay), "/c", "Solicitado pelo Phone Remote"],
                           check=True, capture_output=True, creationflags=CREATE_NO_WINDOW)
        except (OSError, subprocess.CalledProcessError) as exc:
            log.warning("Falha ao agendar %s: %s", action, exc)
            raise Unavailable("Não foi possível agendar a operação.") from exc
        return delay

    def cancel_power(self) -> bool:
        _require_windows()
        result = subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=CREATE_NO_WINDOW)
        return result.returncode == 0
