"""Início automático com o Windows via HKCU\\...\\Run (não exige administrador)."""
import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "PhoneRemote"


def _reg():
    import winreg  # só existe no Windows; importado sob demanda (e substituído nos testes)
    return winreg


def launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --background'
    script = Path(__file__).resolve().parent.parent / "phone_remote.pyw"
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return f'"{pythonw}" "{script}" --background'


def is_enabled() -> bool:
    reg = _reg()
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_READ) as key:
            value, _ = reg.QueryValueEx(key, VALUE_NAME)
    except FileNotFoundError:
        return False
    return str(value).strip().lower() == launch_command().lower()


def enable() -> None:
    reg = _reg()
    with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE) as key:
        reg.SetValueEx(key, VALUE_NAME, 0, reg.REG_SZ, launch_command())


def disable() -> None:
    reg = _reg()
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE) as key:
            reg.DeleteValue(key, VALUE_NAME)
    except FileNotFoundError:
        pass
