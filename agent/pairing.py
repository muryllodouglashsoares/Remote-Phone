"""Endereços do notebook e dados de pareamento (URL + QR Code)."""
import ipaddress
import socket
from urllib.parse import quote

import psutil
import qrcode

from agent.network import local_ip


def private_ipv4s() -> list[str]:
    """IPv4 privados das interfaces ativas; o da rota padrão vem primeiro."""
    found: list[str] = []
    try:
        for addrs in psutil.net_if_addrs().values():
            for a in addrs:
                if a.family != socket.AF_INET:
                    continue
                ip = ipaddress.ip_address(a.address)
                if ip.is_private and not ip.is_loopback and not ip.is_link_local:
                    found.append(a.address)
    except Exception:
        pass
    primary = local_ip()
    ordered = [primary] if primary in found else []
    return ordered + [ip for ip in dict.fromkeys(found) if ip not in ordered]


def pairing_url(host: str, port: int, token: str, alt: str | None = None) -> str:
    """O token vai no fragmento (#): não é enviado ao servidor nem registrado em logs de acesso."""
    url = f"http://{host}:{port}/#t={token}"
    return url + (f"&alt={quote(alt, safe='')}" if alt else "")


def qr_svg(text: str, border: int = 2) -> str:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=0)
    qr.add_data(text)
    qr.make(fit=True)
    matrix = qr.get_matrix()
    parts = []
    for y, row in enumerate(matrix):
        x = 0
        while x < len(row):
            if row[x]:
                start = x
                while x < len(row) and row[x]:
                    x += 1
                parts.append(f"M{start + border},{y + border}h{x - start}v1h-{x - start}z")
            else:
                x += 1
    size = len(matrix) + 2 * border
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
            f'shape-rendering="crispEdges" role="img" aria-label="QR Code de pareamento">'
            f'<rect width="{size}" height="{size}" fill="#fff"/><path d="{"".join(parts)}"/></svg>')
