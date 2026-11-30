"""Abertura de aplicativos da lista fixa e catálogo de apps instalados (para o painel escolher)."""
import hashlib
import logging
import os
import shutil
import sys
import time
from pathlib import Path

import psutil

from agent.errors import Unavailable

log = logging.getLogger("phone_remote.launcher")

# Entradas seguras sempre oferecidas no catálogo.
BUILTIN = [
    ("Explorador de Arquivos", "explorer.exe"),
    ("Calculadora", "calc.exe"),
    ("Bloco de Notas", "notepad.exe"),
    ("Gerenciador de Tarefas", "taskmgr.exe"),
    ("Configurações", "ms-settings:"),
    ("Spotify", "spotify:"),
]
_SKIP_WORDS = ("uninstall", "desinstal", "readme", "léame", "ajuda", "help", "license", "licença")
CATALOG_TTL = 60.0
ALWAYS_NEW = {"explorer.exe"}  # sempre em execução: abrir de novo cria uma janela nova, o que se quer


def catalog_key(target: str) -> str:
    return hashlib.sha1(target.lower().encode("utf-8")).hexdigest()[:12]


class Launcher:
    def __init__(self, cache_dir: Path | None = None):
        self.cache_dir = Path(cache_dir) / "icons" if cache_dir else None
        self._catalog: list[dict] = []
        self._catalog_at = -1e9
        self._no_icon: set[str] = set()

    # ---------- abrir ----------
    def open(self, target: str) -> None:
        if sys.platform != "win32":
            raise Unavailable("Abrir aplicativos só é possível no Windows.")
        try:
            os.startfile(target)  # noqa: S606 - alvo vem da lista fixa, nunca do celular
        except OSError as exc:
            log.warning("Falha ao abrir um app configurado: %s", exc)  # detalhes só no log
            raise Unavailable("Não foi possível abrir este app.") from exc

    # ---------- já está aberto? (ambientes evitam processos duplicados) ----------
    def is_running(self, target: str) -> bool:
        exe = self._exe_name(target)
        if not exe or exe in ALWAYS_NEW:
            return False
        try:
            return any((p.info["name"] or "").lower() == exe for p in psutil.process_iter(["name"]))
        except Exception:
            return False

    def _exe_name(self, target: str) -> str | None:
        low = target.lower()
        if low.endswith(".lnk"):
            low = (self._lnk_target(target) or "").lower()
        return Path(low).name if low.endswith(".exe") else None

    @staticmethod
    def _lnk_target(path: str) -> str | None:
        if sys.platform != "win32":
            return None
        try:
            import comtypes
            import comtypes.client
            comtypes.CoInitialize()
            try:
                return comtypes.client.CreateObject("WScript.Shell").CreateShortCut(path).TargetPath
            finally:
                comtypes.CoUninitialize()
        except Exception as exc:
            log.info("Não foi possível resolver um atalho: %s", exc)
            return None

    # ---------- catálogo ----------
    def catalog(self) -> list[dict]:
        """[{key, name, target}] de apps do menu Iniciar + ferramentas básicas (cache de 60 s)."""
        now = time.monotonic()
        if now - self._catalog_at < CATALOG_TTL:
            return self._catalog
        items: dict[str, dict] = {}
        for name, target in BUILTIN:
            items[name.lower()] = {"key": catalog_key(target), "name": name, "target": target}
        for root in self._start_menu_dirs():
            for lnk in root.rglob("*.lnk"):
                name = lnk.stem
                if any(w in name.lower() for w in _SKIP_WORDS) or name.lower() in items:
                    continue
                items[name.lower()] = {"key": catalog_key(str(lnk)), "name": name, "target": str(lnk)}
        self._catalog = sorted(items.values(), key=lambda i: i["name"].lower())
        self._catalog_at = now
        return self._catalog

    @staticmethod
    def _start_menu_dirs() -> list[Path]:
        if sys.platform != "win32":
            return []
        rel = Path("Microsoft") / "Windows" / "Start Menu" / "Programs"
        roots = [os.environ.get("ProgramData"), os.environ.get("APPDATA")]
        return [Path(r) / rel for r in roots if r and (Path(r) / rel).is_dir()]

    # ---------- ícones ----------
    def icon_png(self, target: str) -> bytes | None:
        key = catalog_key(target)
        cached = self.cache_dir / f"{key}.png" if self.cache_dir else None
        if cached and cached.is_file():
            return cached.read_bytes()
        if key in self._no_icon or sys.platform != "win32":
            return None
        path = self._resolve_path(target)
        data = None
        if path:
            from agent.services.icons import icon_png
            try:
                data = icon_png(path)
            except Exception as exc:
                log.info("Sem ícone para um app: %s", exc)
        if data is None:
            self._no_icon.add(key)
            return None
        if cached:
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(data)
        return data

    @staticmethod
    def _resolve_path(target: str) -> str | None:
        low = target.lower()
        if low.startswith(("http://", "https://")) or (low.endswith(":") and "\\" not in low):
            return None  # URL ou protocolo (spotify:, ms-settings:): sem arquivo para extrair
        if Path(target).exists():
            return target
        return shutil.which(target)
