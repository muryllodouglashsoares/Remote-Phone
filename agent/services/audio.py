"""Volume e mudo do dispositivo de saída padrão (pycaw / Core Audio)."""
import gc
import logging
import sys

from agent.errors import Unavailable

log = logging.getLogger("phone_remote.audio")


class WindowsAudio:
    def _with_endpoint(self, fn):
        if sys.platform != "win32":
            raise Unavailable("Controle de volume disponível apenas no Windows.")
        try:
            from ctypes import POINTER, cast

            import comtypes
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        except ImportError as exc:
            raise Unavailable("Biblioteca de áudio (pycaw) não instalada.") from exc

        comtypes.CoInitialize()
        dev = endpoint = iface = None
        try:
            dev = AudioUtilities.GetSpeakers()
            if dev is None:
                raise Unavailable("Nenhum dispositivo de áudio disponível.")
            if hasattr(dev, "EndpointVolume"):  # pycaw recente
                endpoint = dev.EndpointVolume
            else:
                iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
                endpoint = cast(iface, POINTER(IAudioEndpointVolume))
            return fn(endpoint)
        except Unavailable:
            raise
        except Exception as exc:  # COMError, OSError...
            log.warning("Falha ao acessar o áudio: %s", exc)
            raise Unavailable("Não foi possível acessar o áudio do Windows.") from exc
        finally:
            # Os ponteiros COM precisam ser liberados antes de CoUninitialize.
            dev = endpoint = iface = None
            gc.collect()
            comtypes.CoUninitialize()

    def get(self) -> dict:
        return self._with_endpoint(lambda e: {
            "level": round(e.GetMasterVolumeLevelScalar() * 100),
            "muted": bool(e.GetMute()),
        })

    def set_level(self, level: int) -> None:
        level = max(0, min(100, level))

        def apply(e):
            e.SetMasterVolumeLevelScalar(level / 100, None)
            if level > 0 and e.GetMute():  # subir o volume tira do mudo, como no Windows
                e.SetMute(False, None)

        self._with_endpoint(apply)

    def set_muted(self, muted: bool | None) -> None:
        """muted=None alterna; True/False define o estado."""
        self._with_endpoint(
            lambda e: e.SetMute(not e.GetMute() if muted is None else muted, None))
