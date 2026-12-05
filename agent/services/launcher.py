"""Abertura de aplicativos (maximizados e em primeiro plano), catálogo de apps instalados e ícones."""
import hashlib
import io
import logging
import os
import re
import shutil
import sys
import threading
import time
import unicodedata
from pathlib import Path, PureWindowsPath

import psutil

from agent.errors import Unavailable
from agent.services import windows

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
START_GUARD = 4.0       # s: um segundo toque no mesmo app, enquanto ele ainda abre, não cria outra instância
WATCH_TIMEOUT = 20.0    # s: quanto tempo esperar a janela de um app lento antes de desistir
NO_ICON_RETRY = 600.0   # s: depois de uma falha, só tenta extrair o ícone de novo após este tempo
ICON_DIR = "icons-v4"   # v4: ícones de apps da Store via AppsFolder (as pastas antigas guardam o genérico)
BRAND_EXTS = (".png", ".webp")

# Glifo genérico (id do sprite static/icons.svg) para quando não há ícone real a extrair.
_KIND_BY_EXE = {"explorer.exe": "folder", "calc.exe": "calculator", "notepad.exe": "file-text",
                "taskmgr.exe": "activity", "cmd.exe": "terminal", "powershell.exe": "terminal",
                "pwsh.exe": "terminal", "wt.exe": "terminal", "control.exe": "settings",
                "msconfig.exe": "settings", "regedit.exe": "settings"}
# Protocolos (spotify:, ms-settings:) não têm arquivo para extrair o ícone: usa-se o executável conhecido.
# O atalho WindowsApps\Spotify.exe (Microsoft Store) só tem o ícone genérico do Windows: para a Store
# usa-se o item do shell do app (AppsFolder\<AUMID>), que traz o logo real do pacote.
_STORE_ICON_PREFIX = "shell:AppsFolder\\"
_PROTOCOL_ICON_SOURCES = {
    "spotify": (r"%APPDATA%\Spotify\Spotify.exe",
                _STORE_ICON_PREFIX + r"SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"),
    "ms-settings": (r"%WINDIR%\ImmersiveControlPanel\SystemSettings.exe",),
}
_KIND_BY_SCHEME = {"spotify": "music", "mailto": "mail", "ms-settings": "settings"}


def app_kind(target: str) -> str:
    """Glifo genérico apropriado ao alvo, sem expor o caminho. Usado enquanto/quando não há ícone real."""
    low = target.strip().lower()
    if low.startswith(("http://", "https://")):
        return "globe"
    scheme, sep, rest = low.partition(":")
    if sep and len(scheme) > 1 and "\\" not in low and "/" not in scheme:  # protocolo: spotify:, ms-settings:
        return _KIND_BY_SCHEME.get(scheme, "app-window")
    name = PureWindowsPath(low).name
    if name in _KIND_BY_EXE:
        return _KIND_BY_EXE[name]
    try:
        if low and not name.endswith((".exe", ".lnk")) and Path(target).is_dir():
            return "folder"
    except OSError:
        pass
    return "app-window"


def brand_slug(name: str | None) -> str:
    """"Visual Studio Code" -> "visual-studio-code" (nome do arquivo de uma logo local em brands/)."""
    text = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def catalog_key(target: str) -> str:
    return hashlib.sha1(target.lower().encode("utf-8")).hexdigest()[:12]


class Launcher:
    def __init__(self, cache_dir: Path | None = None, manager=None, shell=None, brand_dirs=None):
        self.cache_dir = Path(cache_dir) / ICON_DIR if cache_dir else None
        # Logos oficiais guardadas localmente (têm prioridade sobre o ícone extraído): a pasta do usuário
        # (%APPDATA%\PhoneRemote\brands) e a pasta static/brands do projeto. Nada é baixado da internet.
        dirs = brand_dirs if brand_dirs is not None else self._default_brand_dirs(cache_dir)
        self.brand_dirs = [Path(d) for d in dirs]
        self._catalog: list[dict] = []
        self._catalog_at = -1e9
        self._no_icon: dict[str, float] = {}
        self._icon_lock = threading.Lock()
        self._lock = threading.Lock()
        self._started: dict[str, float] = {}
        self._lnk_cache: dict[str, tuple[float, tuple[str, str]]] = {}
        # Pontos de injeção (testes): janelas, início do processo, relógio e thread de acompanhamento.
        self._wm = manager if manager is not None else windows.default_manager()
        self._shell = shell or self._shell_windows
        self._extract = self._windows_extract if sys.platform == "win32" else None
        self._now, self._sleep = time.monotonic, time.sleep
        self._spawn = lambda fn: threading.Thread(target=fn, name="launcher-watch", daemon=True).start()

    # ---------- abrir ----------
    @staticmethod
    def _shell_windows(target: str) -> int | None:
        if sys.platform != "win32":
            raise Unavailable("Abrir aplicativos só é possível no Windows.")
        try:
            return windows.shell_start(target)
        except OSError as exc:
            log.warning("Falha ao abrir um app configurado: %s", exc)  # detalhes só no log
            raise Unavailable("Não foi possível abrir este app.") from exc

    def open(self, target: str) -> str:
        """Abre o alvo (da lista fixa, nunca vindo do celular) maximizado e em primeiro plano.
        Se o app já tem janela, ativa a existente em vez de criar outra instância. Não bloqueia esperando
        apps lentos: a janela é localizada em segundo plano. Devolve "activated" ou "launched"."""
        if self.focus(target):
            return "activated"
        key = catalog_key(target)
        with self._lock:
            now = self._now()
            if now - self._started.get(key, -1e9) < START_GUARD:
                return "launched"  # toque repetido enquanto o app ainda abre
            self._started[key] = now
        before = set(self._wm.app_windows()) if self._wm else set()
        fg0 = self._wm.foreground() if self._wm else 0
        try:
            pid = self._shell(target)
        except Exception:
            with self._lock:
                self._started.pop(key, None)  # falhou: o próximo toque pode tentar de novo
            raise
        if self._wm:
            self._spawn(lambda: self._bring_up(pid, before, fg0))
        return "launched"

    def focus(self, target: str) -> bool:
        """Se o app já tem janela aberta, restaura/maximiza e traz para a frente. True se havia janela."""
        if self._wm is None:
            return False
        exe, has_args = self._exe_info(target)
        if not exe or exe in ALWAYS_NEW or has_args:  # atalho com argumentos = outra coisa (ex.: perfil)
            return False
        pids = self._pids_named(exe)
        wins = self._wm.windows_of(pids) if pids else []
        if not wins:
            return False  # aberto sem janela (bandeja/segundo plano): quem chama inicia o app normalmente
        try:
            if not self._wm.activate(wins[0]):
                log.info("O Windows não permitiu dar foco à janela; ela foi levada para a frente.")
        except Exception:
            log.exception("Falha ao ativar a janela de um app aberto.")
        return True

    # ---------- acompanhar a janela de um app que está abrindo ----------
    def _bring_up(self, pid: int | None, before: set[int], fg0: int) -> None:
        try:
            hwnd = self._wait_window(pid, before, fg0)
            if hwnd is None:
                log.info("A janela do app não apareceu em %.0f s; nada foi ativado.", WATCH_TIMEOUT)
            elif not self._wm.activate(hwnd):
                log.info("O Windows não permitiu dar foco à janela; ela foi levada para a frente.")
        except Exception:
            log.exception("Falha ao ativar a janela de um app recém-aberto.")

    def _wait_window(self, pid: int | None, before: set[int], fg0: int) -> int | None:
        """Espera (com intervalos crescentes, até WATCH_TIMEOUT) a janela do app e devolve seu hwnd."""
        deadline, delay = self._now() + WATCH_TIMEOUT, 0.1
        while True:
            alive = pid is not None and psutil.pid_exists(pid)
            final = self._now() >= deadline
            owned = ({pid} | self._descendants(pid)) if alive else set()
            hwnd = self._pick_window(owned, before, fg0, allow_new=final or not alive)
            if hwnd or final:
                return hwnd
            self._sleep(delay)
            delay = min(delay * 1.6, 0.5)

    def _pick_window(self, owned: set[int], before: set[int], fg0: int, allow_new: bool) -> int | None:
        wm = self._wm
        wins = wm.app_windows()  # da mais acima para a mais abaixo
        for hwnd in wins:
            if owned and wm.pid_of(hwnd) in owned:
                return hwnd
        if allow_new:  # o processo já saiu (UWP, repasse a instância existente): janela nova ou em foco
            for hwnd in wins:
                if hwnd not in before:
                    return hwnd
            fg = wm.foreground()
            if fg and fg != fg0 and fg in wins:
                return fg
        return None

    @staticmethod
    def _descendants(pid: int) -> set[int]:
        try:
            return {c.pid for c in psutil.Process(pid).children(recursive=True)}
        except Exception:
            return set()

    @staticmethod
    def _pids_named(exe: str) -> set[int]:
        try:
            return {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == exe}
        except Exception:
            return set()

    # ---------- resolução do executável de um alvo ----------
    def _exe_info(self, target: str) -> tuple[str | None, bool]:
        """(nome do .exe, tem argumentos?) de .exe/.lnk; (None, False) para pastas, URLs e protocolos."""
        low = target.lower()
        args = ""
        if low.endswith(".lnk"):
            low, args = (t.lower() for t in self._lnk_info(target))
        return (PureWindowsPath(low).name if low.endswith(".exe") else None), bool(args.strip())

    def _lnk_info(self, path: str) -> tuple[str, str]:
        """(destino, argumentos) de um atalho .lnk, com cache invalidado pela data do arquivo."""
        try:
            mtime = Path(path).stat().st_mtime
        except OSError:
            mtime = 0.0
        hit = self._lnk_cache.get(path)
        if hit and hit[0] == mtime:
            return hit[1]
        info = self._read_lnk(path)
        self._lnk_cache[path] = (mtime, info)
        return info

    @staticmethod
    def _read_lnk(path: str) -> tuple[str, str]:
        if sys.platform != "win32":
            return "", ""
        try:
            import comtypes
            import comtypes.client
            comtypes.CoInitialize()
            try:
                link = comtypes.client.CreateObject("WScript.Shell").CreateShortCut(path)
                return link.TargetPath or "", link.Arguments or ""
            finally:
                comtypes.CoUninitialize()
        except Exception as exc:
            log.info("Não foi possível resolver um atalho: %s", exc)
            return "", ""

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
    @staticmethod
    def _default_brand_dirs(cache_dir) -> list[Path]:
        from agent.paths import static_dir
        dirs = [Path(cache_dir) / "brands"] if cache_dir else []
        return [*dirs, static_dir() / "brands"]

    def brand_png(self, name: str | None) -> bytes | None:
        """Logo local (brands/<nome-do-app>.png) normalizada: recortada, centralizada, até MAX_SIDE px."""
        slug = brand_slug(name)
        if not slug:
            return None
        for folder in self.brand_dirs:
            for ext in BRAND_EXTS:
                path = folder / f"{slug}{ext}"
                try:
                    if not path.is_file():
                        continue
                    from PIL import Image

                    from agent.services.icons import fit_logo
                    with Image.open(path) as img:
                        fitted = fit_logo(img.convert("RGBA"))
                    if fitted is None:
                        continue
                    out = io.BytesIO()
                    fitted.save(out, "PNG", optimize=True)
                    return out.getvalue()
                except Exception as exc:  # imagem corrompida: cai para o ícone do executável
                    log.info("Logo local ignorada (%s): %r", path.name, exc)
        return None

    def icon_png(self, target: str, name: str | None = None) -> bytes | None:
        """PNG do logo do alvo: primeiro a logo local (brands/), depois o ícone real extraído do executável
        (cache em disco quando possível). None se não houver nenhum: o painel usa o glifo genérico."""
        brand = self.brand_png(name)
        if brand is not None:
            return brand
        key = catalog_key(target)
        cached = self.cache_dir / f"{key}.png" if self.cache_dir else None
        data = self._read_cache(cached, target)
        if data is not None:
            return data
        if self._extract is None or self._icon_failed(key):
            return None
        with self._icon_lock:  # uma extração por vez: evita GDI em paralelo e trabalho repetido
            data = self._read_cache(cached, target)
            if data is not None:
                return data
            path = self._resolve_path(target)
            if path:
                try:
                    data = self._extract(path)
                except Exception as exc:
                    log.info("Sem ícone para um app: %s", exc)
            if data is None:
                self._no_icon[key] = self._now()
                return None
            self._no_icon.pop(key, None)
            if cached:
                cached.parent.mkdir(parents=True, exist_ok=True)
                tmp = cached.with_suffix(".tmp")
                tmp.write_bytes(data)
                tmp.replace(cached)
            return data

    @staticmethod
    def _windows_extract(path: str) -> bytes | None:
        from agent.services.icons import icon_png
        return icon_png(path)

    def _icon_failed(self, key: str) -> bool:
        failed_at = self._no_icon.get(key)
        return failed_at is not None and self._now() - failed_at < NO_ICON_RETRY

    @staticmethod
    def _read_cache(cached: Path | None, target: str) -> bytes | None:
        """Ícone em cache, desde que o arquivo do app não seja mais novo que ele (app atualizado)."""
        if not cached:
            return None
        try:
            stat = cached.stat()
            if os.path.isabs(target) and Path(target).stat().st_mtime > stat.st_mtime:
                return None
            return cached.read_bytes()
        except OSError:
            return None

    def warm_icons(self, targets: list[str]) -> None:
        """Extrai em segundo plano os ícones que faltam, para o painel já os encontrar prontos."""
        def run():
            for target in targets:
                try:
                    self.icon_png(target)
                except Exception:
                    log.exception("Falha ao preparar um ícone.")
        threading.Thread(target=run, name="icon-warmup", daemon=True).start()

    @staticmethod
    def _resolve_path(target: str) -> str | None:
        low = target.lower()
        if low.startswith(("http://", "https://")):
            return None  # site: sem arquivo para extrair
        if low.endswith(":") and "\\" not in low:  # protocolo (spotify:, ms-settings:): usa o exe conhecido
            sources = _PROTOCOL_ICON_SOURCES.get(low[:-1], ())
            for template in sources:
                candidate = os.path.expandvars(template)
                if "%" not in candidate and not candidate.startswith("shell:") and Path(candidate).is_file():
                    return candidate
            # app da Store: item do shell (o extrator devolve None se o app não estiver instalado)
            if sys.platform != "win32":
                return None
            return next((t for t in sources if t.startswith("shell:")), None)
        if Path(target).exists():
            return target
        return shutil.which(target)
