"""Configuração persistente (config.json): porta, token e apps extras (sites, pastas) do usuário."""
import json
import logging
import re
import secrets
import threading
from pathlib import Path

log = logging.getLogger("phone_remote.config")

DEFAULT_PORT = 8765
DEFAULT_HOSTNAME = "notebook"  # nome mDNS: notebook.local
_HOSTNAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,30}[a-z0-9])?$")

# Os apps abertos pelo painel vêm do próprio notebook (menu Iniciar + ferramentas básicas). "apps" no
# config.json é só para extras que o menu Iniciar não lista: cada item é {"name": ..., "target": ...}, e
# "target" aceita caminho de .exe/.lnk, pasta ou protocolo/site (ms-settings:, https://...).
# O celular nunca envia alvos.


class Config:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self._data: dict = {}
        self._token_listeners: list = []
        self._load()

    # ---------- leitura ----------
    @property
    def token(self) -> str:
        return self._data["token"]

    @property
    def port(self) -> int:
        return self._data["port"]

    @property
    def hostname(self) -> str:
        return self._data["hostname"]

    @property
    def apps(self) -> list[dict]:
        with self._lock:
            return [dict(a) for a in self._data["apps"]]

    # ---------- persistência ----------
    def _load(self) -> None:
        data = None
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                bad = self.path.with_suffix(".json.bad")
                self.path.replace(bad)
                log.error("config.json inválido; cópia salva em %s e novo arquivo criado.", bad.name)
        if not isinstance(data, dict):
            data = {}
        port = data.get("port")
        data["port"] = port if isinstance(port, int) and 0 < port < 65536 else DEFAULT_PORT
        if not isinstance(data.get("token"), str) or not data["token"]:
            data["token"] = secrets.token_urlsafe(32)
        host = str(data.get("hostname", "")).strip().lower()
        data["hostname"] = host if _HOSTNAME_RE.match(host) else DEFAULT_HOSTNAME
        raw_apps = data.get("apps")
        data["apps"] = [
            {"name": a["name"].strip()[:40], "target": a["target"].strip()}
            for a in (raw_apps if isinstance(raw_apps, list) else [])
            if isinstance(a, dict) and isinstance(a.get("name"), str) and isinstance(a.get("target"), str)
            and a["name"].strip() and a["target"].strip()
        ]
        data.pop("environments", None)  # recurso removido: versões antigas guardavam ambientes aqui
        self._data = data
        self.save()

    # ---------- token ----------
    def add_token_listener(self, callback) -> None:
        """callback(novo_token) é chamado após cada troca de token."""
        self._token_listeners.append(callback)

    def rotate_token(self) -> str:
        """Gera um novo token. Todo celular pareado com o anterior passa a receber 401."""
        with self._lock:
            self._data["token"] = secrets.token_urlsafe(32)
            self.save()
            token = self._data["token"]
        for cb in self._token_listeners:
            cb(token)
        log.info("Token de pareamento trocado; dispositivos anteriores desconectados.")
        return token

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
