"""Publica notebook.local via mDNS (zeroconf) e se recupera de troca de rede e suspensão."""
import logging
import socket
import threading
import time

from agent import pairing

log = logging.getLogger("phone_remote.mdns")


def _resolves_elsewhere(name: str, own_ips: list[str]) -> bool:
    """True se outro dispositivo já responde por <name>.local (conflito de hostname)."""
    try:
        found = {r[4][0] for r in socket.getaddrinfo(f"{name}.local", None, socket.AF_INET)}
    except OSError:
        return False
    return bool(found) and not found <= set(own_ips)


class MdnsPublisher:
    def __init__(self, hostname: str, port: int, ips_provider=None, zeroconf_factory=None,
                 conflict_check=_resolves_elsewhere, interval: float = 30.0):
        self.base_hostname, self.port, self.interval = hostname, port, interval
        self._ips_provider = ips_provider or pairing.private_ipv4s
        self._factory = zeroconf_factory
        self._conflict_check = conflict_check
        self._zc = None
        self._ips: list[str] = []
        self._name: str | None = None
        self._error: str | None = None
        self._last_tick = time.time()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()

    # ---------- estado ----------
    def snapshot(self) -> dict:
        with self._lock:
            return {"active": self._zc is not None, "hostname": f"{self._name}.local" if self._name else None,
                    "ips": list(self._ips), "error": self._error}

    # ---------- ciclo de vida ----------
    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="phone-remote-mdns", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            self._close()

    def _loop(self) -> None:
        self.tick()
        while not self._stop.wait(self.interval):
            self.tick()

    def tick(self, now: float | None = None) -> None:
        """Reavalia a rede; refaz o registro se o IP mudou, se não há registro ou após suspensão."""
        now = time.time() if now is None else now
        with self._lock:
            suspended = now - self._last_tick > self.interval * 3  # relógio saltou: o PC dormiu
            self._last_tick = now
            ips = self._ips_provider()
            if self._zc is not None and ips == self._ips and not suspended:
                return
            self._close()
            if not ips:
                self._error = "Sem rede local no momento."
                return
            self._register(ips)

    def _register(self, ips: list[str]) -> None:
        try:
            from zeroconf import ServiceInfo, Zeroconf
            name = self._free_name(ips)
            info = ServiceInfo(
                "_http._tcp.local.", f"Phone Remote ({name})._http._tcp.local.",
                addresses=[socket.inet_aton(ip) for ip in ips], port=self.port,
                properties={"path": "/"}, server=f"{name}.local.")
            zc = (self._factory or Zeroconf)()
            zc.register_service(info, allow_name_change=True)
        except Exception as exc:
            self._error = f"{type(exc).__name__}: {exc}"
            log.warning("mDNS indisponível: %s", self._error)
            return
        self._zc, self._ips, self._name, self._error = zc, ips, name, None
        log.info("mDNS ativo: %s.local -> %s", name, ", ".join(ips))

    def _free_name(self, ips: list[str]) -> str:
        for suffix in ("", "-2", "-3", "-4"):
            candidate = f"{self.base_hostname}{suffix}"
            if not self._conflict_check(candidate, ips):
                if suffix:
                    log.warning("Nome %s.local já em uso na rede; usando %s.local.",
                                self.base_hostname, candidate)
                return candidate
        raise RuntimeError("Nenhum nome mDNS livre encontrado.")

    def _close(self) -> None:
        zc, self._zc, self._name = self._zc, None, None
        if zc is not None:
            try:
                zc.unregister_all_services()
                zc.close()
            except Exception as exc:  # rede já caiu; nada a fazer
                log.debug("Falha ao fechar mDNS: %s", exc)
