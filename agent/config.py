"""Configuração persistente (config.json): porta, token, lista fixa de apps e ambientes do usuário."""
import json
import logging
import re
import secrets
import threading
import uuid
from pathlib import Path

log = logging.getLogger("phone_remote.config")

DEFAULT_PORT = 8765
DEFAULT_HOSTNAME = "notebook"  # nome mDNS: notebook.local
_HOSTNAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,30}[a-z0-9])?$")

# Só estes alvos podem ser abertos. "target" aceita caminho de .exe/.lnk, pasta ou
# protocolo (spotify:, ms-settings:, https://...). O celular nunca envia alvos.
DEFAULT_APPS = [
    {"name": "Spotify", "target": "spotify:"},
    {"name": "Navegador", "target": "https://www.google.com"},
    {"name": "Explorador", "target": "explorer.exe"},
    {"name": "Calculadora", "target": "calc.exe"},
    {"name": "Configurações", "target": "ms-settings:"},
]


MAX_ENVIRONMENTS = 30  # ambientes são criados pelo usuário; o limite só evita crescimento sem fim


def new_id() -> str:
    return uuid.uuid4().hex[:8]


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

    @property
    def environments(self) -> list[dict]:
        with self._lock:
            return [{**e, "apps": list(e["apps"])} for e in self._data["environments"]]

    def app_target(self, app_id: str) -> str | None:
        with self._lock:
            for a in self._data["apps"]:
                if a["id"] == app_id:
                    return a["target"]
        return None

    @staticmethod
    def _clean_environments(raw, apps: list[dict]) -> list[dict]:
        """Ambientes são sempre do usuário: sem configuração salva (ou formato inválido) a lista começa vazia.
        Ambientes já salvos (inclusive os que versões antigas criaram sozinhas) são preservados."""
        if not isinstance(raw, list):
            return []
        ids = {a["id"] for a in apps}
        envs, seen = [], set()
        for e in raw:
            if not (isinstance(e, dict) and isinstance(e.get("id"), str) and e["id"] not in seen
                    and isinstance(e.get("name"), str) and e["name"].strip()):
                continue
            seen.add(e["id"])
            members = [i for i in dict.fromkeys(e.get("apps") or []) if i in ids]
            envs.append({"id": e["id"], "name": e["name"].strip()[:40], "apps": members})
        return envs

    # ---------- edição de apps (apenas por catálogo/ids; o alvo nunca vem do celular) ----------
    @staticmethod
    def _clean_name(name: str) -> str:
        name = " ".join(str(name).split())
        if not 1 <= len(name) <= 40:
            raise ValueError("O nome deve ter de 1 a 40 caracteres.")
        return name

    def add_app(self, name: str, target: str) -> str:
        with self._lock:
            app_id = new_id()
            self._data["apps"].append({"id": app_id, "name": self._clean_name(name), "target": target})
            self.save()
            return app_id

    def rename_app(self, app_id: str, name: str) -> bool:
        with self._lock:
            for a in self._data["apps"]:
                if a["id"] == app_id:
                    a["name"] = self._clean_name(name)
                    self.save()
                    return True
        return False

    def remove_app(self, app_id: str) -> bool:
        with self._lock:
            before = len(self._data["apps"])
            self._data["apps"] = [a for a in self._data["apps"] if a["id"] != app_id]
            for env in self._data["environments"]:  # um ambiente não pode apontar para app removido
                env["apps"] = [i for i in env["apps"] if i != app_id]
            changed = len(self._data["apps"]) != before
            if changed:
                self.save()
            return changed

    def reorder_apps(self, ids: list[str]) -> None:
        with self._lock:
            by_id = {a["id"]: a for a in self._data["apps"]}
            if sorted(ids) != sorted(by_id):
                raise ValueError("A nova ordem deve conter exatamente os apps existentes.")
            self._data["apps"] = [by_id[i] for i in ids]
            self.save()

    def _check_app_ids(self, app_ids: list[str]) -> list[str]:
        known = [a["id"] for a in self._data["apps"]]  # a ordem da lista de apps define a ordem de abertura
        if len(set(app_ids)) != len(app_ids) or not set(app_ids) <= set(known):
            raise ValueError("Lista de apps inválida.")
        return sorted(app_ids, key=known.index)

    def add_environment(self, name: str, app_ids: list[str] | None = None) -> str:
        """Cria um ambiente (nome + apps JÁ cadastrados). Devolve o id."""
        with self._lock:
            if len(self._data["environments"]) >= MAX_ENVIRONMENTS:
                raise ValueError("Limite de ambientes atingido.")
            env = {"id": new_id(), "name": self._clean_name(name), "apps": self._check_app_ids(app_ids or [])}
            self._data["environments"].append(env)
            self.save()
            return env["id"]

    def remove_environment(self, env_id: str) -> bool:
        with self._lock:
            before = len(self._data["environments"])
            self._data["environments"] = [e for e in self._data["environments"] if e["id"] != env_id]
            changed = len(self._data["environments"]) != before
            if changed:
                self.save()
            return changed

    def set_environment(self, env_id: str, name: str | None = None, app_ids: list[str] | None = None) -> bool:
        """Renomeia e/ou define os apps do ambiente (somente ids de apps existentes)."""
        with self._lock:
            env = next((e for e in self._data["environments"] if e["id"] == env_id), None)
            if env is None:
                return False
            new_apps = self._check_app_ids(app_ids) if app_ids is not None else None
            new_name = self._clean_name(name) if name is not None else None  # valida tudo antes de alterar
            if new_apps is not None:
                env["apps"] = new_apps
            if new_name is not None:
                env["name"] = new_name
            self.save()
            return True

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
        if not isinstance(raw_apps, list):
            raw_apps = [dict(a) for a in DEFAULT_APPS]
        apps, seen = [], set()
        for a in raw_apps:
            if not (isinstance(a, dict) and isinstance(a.get("name"), str)
                    and isinstance(a.get("target"), str) and a["name"].strip() and a["target"].strip()):
                continue
            app_id = a.get("id") if isinstance(a.get("id"), str) and a.get("id") not in seen else new_id()
            seen.add(app_id)
            apps.append({"id": app_id, "name": a["name"].strip()[:40], "target": a["target"].strip()})
        data["apps"] = apps
        data["environments"] = self._clean_environments(data.get("environments"), apps)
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
