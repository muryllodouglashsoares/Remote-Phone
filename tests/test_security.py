import pytest
from fastapi.testclient import TestClient

from agent.security import is_local_network, token_matches


def api_paths(app):
    """Todas as (método, caminho) de /api, lidas do esquema OpenAPI (independe da versão do FastAPI)."""
    paths = []
    for path, methods in app.openapi()["paths"].items():
        if path.startswith("/api/") and path != "/api/ping":
            paths.extend((m.upper(), path) for m in methods)
    return paths


def test_valid_token_is_accepted(client):
    assert client.get("/api/status").status_code == 200


@pytest.mark.parametrize("token", ["", "errado", "x" * 500])
def test_invalid_token_is_rejected(app, token):
    with TestClient(app, client=("192.168.1.50", 1), headers={"X-Token": token}) as c:
        assert c.get("/api/status").status_code == 401


def test_missing_token_is_rejected(anon):
    assert anon.get("/api/status").status_code == 401


EXTERNAL = ["8.8.8.8", "93.184.216.34", "2001:4860:4860::8888", "::ffff:8.8.8.8", "testclient", ""]


@pytest.mark.parametrize("ip", EXTERNAL)
def test_external_ip_is_blocked_even_with_token(app, config, ip):
    with TestClient(app, client=(ip, 1), headers={"X-Token": config.token}) as c:
        assert c.get("/api/status").status_code == 403
        assert c.get("/").status_code == 403


LOCAL = ["192.168.0.10", "10.1.2.3", "172.16.5.5", "127.0.0.1", "169.254.1.1", "::1", "fe80::1"]


@pytest.mark.parametrize("ip", LOCAL)
def test_local_ips_are_allowed(app, config, ip):
    with TestClient(app, client=(ip, 1), headers={"X-Token": config.token}) as c:
        assert c.get("/api/status").status_code == 200


def test_ipv4_mapped_ipv6_cannot_bypass_filter():
    assert not is_local_network("::ffff:8.8.8.8")
    assert is_local_network("::ffff:192.168.1.5")


def test_token_comparison():
    assert token_matches("abc", "abc")
    assert not token_matches("abc", "abd")
    assert not token_matches("", "")  # token vazio nunca autentica


def test_every_api_route_requires_token(app, anon):
    routes = api_paths(app)
    assert routes, "nenhuma rota /api encontrada"
    for method, path in routes:
        url = path.replace("{app_id}", "x").replace("{env_id}", "x").replace("{action}", "x")
        url = url.replace("{key}", "x")
        res = anon.request(method, url)
        assert res.status_code == 401, f"{method} {path} não exige token"


def test_ping_is_public_and_minimal(anon):
    res = anon.get("/api/ping")
    assert res.status_code == 200
    assert set(res.json()) == {"app", "version"}
