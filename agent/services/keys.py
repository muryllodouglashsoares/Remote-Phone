"""Envio de teclas ao Windows (teclas de mídia e de navegação)."""
import ctypes
import sys

from agent.errors import Unavailable

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002


def press_key(vk: int) -> None:
    if sys.platform != "win32":
        raise Unavailable("Disponível apenas no Windows.")
    user32 = ctypes.windll.user32
    user32.keybd_event(vk, 0, KEYEVENTF_EXTENDEDKEY, 0)
    user32.keybd_event(vk, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
