"""Rotas /local: pareamento e gerenciamento. Só atendem o próprio notebook (loopback)."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from agent import pairing
from agent.config import Config
from agent.mdns import MdnsPublisher
from agent.security import DeviceRegistry, is_loopback

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "[::1]"}


def require_loopback(request: Request, response: Response) -> None:
    """Defesa em profundidade: origem loopback, Host de loopback (anti DNS-rebinding) e
    Origin idêntico ao Host (anti CSRF vindo de outro site aberto no notebook)."""
    client = request.client.host if request.client else ""
    host_header = request.headers.get("host", "").lower()
    hostname = host_header.rsplit(":", 1)[0] if ":" in host_header.rstrip("]") else host_header
    origin = request.headers.get("origin")
    if not is_loopback(client) or hostname not in LOOPBACK_HOSTS or (
            origin is not None and origin.lower() != f"http://{host_header}"):
        raise HTTPException(status_code=403, detail="Disponível apenas no próprio notebook.")
    response.headers["Cache-Control"] = "no-store"


def build_router(config: Config, devices: DeviceRegistry, mdns: MdnsPublisher | None) -> APIRouter:
    router = APIRouter(dependencies=[Depends(require_loopback)])

    def payload(mode: str | None = None, ip: str | None = None) -> dict:
        ips = pairing.private_ipv4s()
        chosen = ip if ip in ips else (ips[0] if ips else "127.0.0.1")
        m = mdns.snapshot() if mdns else {"active": False, "hostname": None, "error": "mDNS desativado."}
        name_ok = bool(m["active"] and m["hostname"])
        use_name = name_ok and mode != "ip"  # nome fixo é o padrão quando disponível
        ip_origin = f"http://{chosen}:{config.port}"
        name_origin = f"http://{m['hostname']}:{config.port}" if name_ok else None
        if use_name:
            url = pairing.pairing_url(m["hostname"], config.port, config.token, alt=ip_origin)
        else:
            url = pairing.pairing_url(chosen, config.port, config.token, alt=name_origin)
        return {
            "mode": "name" if use_name else "ip", "url": url, "qr_svg": pairing.qr_svg(url),
            "ip": chosen, "ips": ips, "port": config.port,
            "mdns": {"active": name_ok, "hostname": m["hostname"], "error": m["error"]},
            "devices": devices.recent(),
        }

    @router.get("/pairing")
    def get_pairing(mode: str | None = None, ip: str | None = None):
        return payload(mode, ip)

    @router.post("/rotate-token")
    def rotate_token():
        """Invalida o token atual (desconecta todos os celulares) e devolve o novo pareamento."""
        config.rotate_token()
        return payload()

    return router
