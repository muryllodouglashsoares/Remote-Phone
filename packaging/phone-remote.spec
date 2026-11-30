# -*- mode: python ; coding: utf-8 -*-
# Gera dist/PhoneRemote.exe (executável único, sem console).
#   python -m PyInstaller packaging/phone-remote.spec --noconfirm
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent

hidden = ["pystray._win32", "uvicorn.logging", "uvicorn.loops.auto", "uvicorn.protocols.http.auto",
          "uvicorn.protocols.websockets.auto", "uvicorn.lifespan.on"]
for pkg in ("pycaw", "comtypes", "zeroconf", "screen_brightness_control", "winrt"):
    try:
        hidden += collect_submodules(pkg)
    except Exception:
        pass  # pacote ausente neste ambiente; o build avisa em tempo de execução

a = Analysis(
    [str(ROOT / "phone_remote.pyw")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "static"), "static")],
    hiddenimports=hidden,
    excludes=["tkinter", "pytest", "ruff"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="PhoneRemote",
    icon=str(ROOT / "packaging" / "icon.ico"),
    console=False,
    upx=False,
)
