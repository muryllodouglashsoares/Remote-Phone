import pytest
from fastapi.testclient import TestClient

from agent import pairing


@pytest.fixture
def local(app):
    with TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 5000)) as c:
        yield c


def test_pairing_data_from_notebook(local, config, monkeypatch):
    monkeypatch.setattr(pairing, "private_ipv4s", lambda: ["192.168.0.20"])
    data = local.get("/local/pairing").json()
    assert data["url"] == f"http://192.168.0.20:{config.port}/#t={config.token}"
    assert data["qr_svg"].startswith("<svg") and "<path" in data["qr_svg"]
    assert local.get("/local/pairing").headers["cache-control"] == "no-store"


def test_pairing_refused_from_other_devices_even_with_token(app, config):
    with TestClient(app, client=("192.168.1.50", 1), headers={"X-Token": config.token}) as phone:
        assert phone.get("/local/pairing").status_code == 403


def test_pairing_refused_for_foreign_host_header(app):
    # DNS rebinding: um site externo apontando para 127.0.0.1 chega com outro Host
    with TestClient(app, base_url="http://evil.example:8765", client=("127.0.0.1", 1)) as c:
        assert c.get("/local/pairing").status_code == 403


def test_pairing_refused_for_cross_origin_request(app):
    with TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 1)) as c:
        assert c.get("/local/pairing", headers={"Origin": "http://evil.example"}).status_code == 403
        assert c.get("/local/pairing", headers={"Origin": "http://127.0.0.1:8765"}).status_code == 200


def test_qr_svg_and_url_helpers():
    svg = pairing.qr_svg("http://192.168.0.2:8765/#t=abc")
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert pairing.pairing_url("h", 1, "tok", "http://x:1") == "http://h:1/#t=tok&alt=http%3A%2F%2Fx%3A1"


def test_private_ipv4s_excludes_loopback_and_link_local(monkeypatch):
    import socket
    from types import SimpleNamespace as NS
    fake = {"lo": [NS(family=socket.AF_INET, address="127.0.0.1")],
            "eth": [NS(family=socket.AF_INET, address="192.168.0.5"),
                    NS(family=socket.AF_INET, address="169.254.3.3"),
                    NS(family=socket.AF_INET, address="8.8.8.8"),
                    NS(family=socket.AF_INET6, address="fe80::1")]}
    monkeypatch.setattr(pairing.psutil, "net_if_addrs", lambda: fake)
    monkeypatch.setattr(pairing, "local_ip", lambda: "192.168.0.5")
    assert pairing.private_ipv4s() == ["192.168.0.5"]
