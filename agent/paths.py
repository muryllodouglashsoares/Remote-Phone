"""Locais de arquivos do aplicativo (configuração, logs, arquivos estáticos)."""
import os
import sys
from pathlib import Path

APP_DIR_NAME = "PhoneRemote"


def data_dir() -> Path:
    """Pasta do usuário para config.json, logs e cache: %APPDATA%\\PhoneRemote no Windows.

    PHONE_REMOTE_HOME sobrescreve (usado em testes e desenvolvimento).
    """
    override = os.environ.get("PHONE_REMOTE_HOME")
    if override:
        path = Path(override)
    elif os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        path = Path(base) / APP_DIR_NAME
    else:
        path = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "phone-remote"
    path.mkdir(parents=True, exist_ok=True)
    return path


def static_dir() -> Path:
    """Painel web: ao lado do código ou dentro do executável (PyInstaller)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "static"
    return Path(__file__).resolve().parent.parent / "static"
