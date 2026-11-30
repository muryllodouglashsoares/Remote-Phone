"""Regras de acesso: somente rede local e comparação de token em tempo constante."""
import hmac
import ipaddress
import logging
import re
import secrets
import threading
import time

log = logging.getLogger("phone_remote.security")


def parse_ip(host: str):
    try:
        ip = ipaddress.ip_address((host or "").split("%")[0])
    except ValueError:
        return None
    return getattr(ip, "ipv4_mapped", None) or ip  # ::ffff:a.b.c.d vale como IPv4


def is_local_network(host: str) -> bool:
    ip = parse_ip(host)
    return bool(ip and (ip.is_private or ip.is_loopback or ip.is_link_local))


def is_loopback(host: str) -> bool:
    ip = parse_ip(host)
    return bool(ip and ip.is_loopback)


def token_matches(provided: str, expected: str) -> bool:
    return bool(expected) and hmac.compare_digest(provided.encode(), expected.encode())


class RateLimitedLog:
    """Evita inundar o log com a mesma ocorrência (ex.: varredura de portas)."""

    def __init__(self, interval: float = 60.0):
        self.interval = interval
        self._last: dict[str, float] = {}

    def warning(self, key: str, msg: str, *args) -> None:
        now = time.monotonic()
        if now - self._last.get(key, -1e9) >= self.interval:
            self._last[key] = now
            log.warning(msg, *args)


_ANDROID_MODEL = re.compile(r"Android [\d.]+; ([^;)]+?)(?: Build|\)|;)")


def device_label(ip: str, user_agent: str) -> str:
    if is_loopback(ip):
        return "Este notebook"
    m = _ANDROID_MODEL.search(user_agent or "")
    return f"Android ({m.group(1).strip()})" if m else "Dispositivo"


class DeviceRegistry:
    """Dispositivos que se autenticaram recentemente (apenas em memória)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._seen: dict[str, dict] = {}

    def touch(self, ip: str, user_agent: str = "") -> bool:
        """Registra uso. Devolve True se for a primeira vez (desde o início ou da troca de token)."""
        now = time.time()
        with self._lock:
            new = ip not in self._seen
            entry = self._seen.setdefault(ip, {"first": now, "label": device_label(ip, user_agent)})
            entry["last"] = now
        if new:
            log.info("Novo dispositivo conectado (%s).", ip)
        return new

    def recent(self, within: float = 300.0) -> list[dict]:
        now = time.time()
        with self._lock:
            rows = [{"ip": ip, "label": e["label"], "seconds_ago": int(now - e["last"]),
                     "first_seen": e["first"]} for ip, e in self._seen.items() if now - e["last"] <= within]
        return sorted(rows, key=lambda r: r["seconds_ago"])

    def clear(self, *_) -> None:
        with self._lock:
            self._seen.clear()


class ConfirmationStore:
    """Códigos de confirmação de uso único e curta duração para ações destrutivas.

    A confirmação é exigida pelo servidor: esconder o botão no painel não bastaria."""

    TTL = 15.0
    MAX_PENDING = 10

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._pending: dict[str, tuple[str, float]] = {}

    def issue(self, action: str) -> str:
        now = self._clock()
        with self._lock:
            self._pending = {c: v for c, v in self._pending.items() if v[1] > now}
            if len(self._pending) >= self.MAX_PENDING:
                self._pending.pop(min(self._pending, key=lambda c: self._pending[c][1]))
            code = secrets.token_urlsafe(9)
            self._pending[code] = (action, now + self.TTL)
            return code

    def consume(self, action: str, code: str) -> bool:
        with self._lock:
            entry = self._pending.pop(code, None)
        return bool(entry and entry[0] == action and entry[1] > self._clock())
