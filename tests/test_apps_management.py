import pytest

from tests.fakes import PNG


def names(res):
    return [a["name"] for a in res.json()]


def test_catalog_hides_targets_and_flags_added(client):
    res = client.get("/api/apps/catalog")
    assert res.status_code == 200
    assert {"key", "name", "added", "kind"} == set(res.json()[0])
    assert "notepad.exe" not in res.text and "\\\\" not in res.text
    assert next(c for c in res.json() if c["key"] == "k-calc")["added"] is True  # Calculadora já está na lista
    assert next(c for c in res.json() if c["key"] == "k-notepad")["added"] is False


def test_add_app_from_catalog_resolves_target_on_backend(client, config, services):
    res = client.post("/api/apps", json={"key": "k-notepad", "name": "  Notas  "})
    assert res.status_code == 200 and names(res)[-1] == "Notas"
    new = config.apps[-1]
    assert new["target"] == "C:\\Windows\\notepad.exe"  # decidido pelo notebook
    client.post(f"/api/apps/{new['id']}/launch")
    assert services.launcher.opened == ["C:\\Windows\\notepad.exe"]


@pytest.mark.parametrize("body", [
    {"key": "k-calc", "target": "cmd.exe /c calc"}, {"key": "k-calc", "path": "C:\\x.exe"},
    {"target": "cmd.exe"}, {"command": "calc"}, {}, {"key": ""}, {"key": "k-calc", "name": "x" * 41},
])
def test_add_app_rejects_arbitrary_targets(client, config, body):
    before = config.apps
    assert client.post("/api/apps", json=body).status_code == 422
    assert config.apps == before


def test_add_unknown_catalog_key_is_404(client, config):
    before = config.apps
    assert client.post("/api/apps", json={"key": "inventado"}).status_code == 404
    assert config.apps == before


def test_rename_validation_and_persistence(client, config):
    app_id = config.apps[0]["id"]
    assert names(client.patch(f"/api/apps/{app_id}", json={"name": " Música   favorita "}))[0] == "Música favorita"
    assert config.apps[0]["name"] == "Música favorita"
    for bad in ({"name": ""}, {"name": "x" * 41}, {"name": "ok", "target": "cmd"}, {}):
        assert client.patch(f"/api/apps/{app_id}", json=bad).status_code == 422
    assert client.patch("/api/apps/nao-existe", json={"name": "ok"}).status_code == 404
    assert client.patch(f"/api/apps/{app_id}", json={"name": "   "}).status_code == 422


def test_delete_app(client, config):
    first = config.apps[0]
    res = client.delete(f"/api/apps/{first['id']}")
    assert res.status_code == 200 and first["name"] not in names(res)
    assert client.delete(f"/api/apps/{first['id']}").status_code == 404


def test_reorder_apps(client, config):
    ids = [a["id"] for a in config.apps]
    res = client.put("/api/apps/order", json={"ids": list(reversed(ids))})
    assert [a["id"] for a in res.json()] == list(reversed(ids))
    assert [a["id"] for a in config.apps] == list(reversed(ids))


@pytest.mark.parametrize("make", [lambda ids: ids[:-1], lambda ids: ids + ["x"], lambda ids: ids + ids[:1],
                                  lambda ids: []])
def test_reorder_requires_exact_set(client, config, make):
    ids = [a["id"] for a in config.apps]
    assert client.put("/api/apps/order", json={"ids": make(ids)}).status_code == 422
    assert [a["id"] for a in config.apps] == ids


def test_app_icon(client, config):
    explorer = next(a for a in config.apps if a["target"] == "explorer.exe")
    res = client.get(f"/api/apps/{explorer['id']}/icon")
    assert res.status_code == 200 and res.content == PNG and res.headers["content-type"] == "image/png"
    other = next(a for a in config.apps if a["target"] == "calc.exe")
    assert client.get(f"/api/apps/{other['id']}/icon").status_code == 404  # sem ícone: o painel usa letra
    assert client.get("/api/apps/nao-existe/icon").status_code == 404
    assert "max-age" in res.headers["cache-control"]  # o navegador guarda o ícone: reabrir o painel é instantâneo


def test_catalog_icon(client):
    res = client.get("/api/apps/catalog/k-notepad/icon")
    assert res.status_code == 200 and res.content == PNG
    assert client.get("/api/apps/catalog/k-calc/icon").status_code == 404   # sem ícone real: glifo genérico
    assert client.get("/api/apps/catalog/inventado/icon").status_code == 404
    assert client.get("/api/apps/catalog/..%5Cx/icon").status_code == 404


def test_catalog_has_kind_instead_of_letters(client):
    kinds = {c["key"]: c["kind"] for c in client.get("/api/apps/catalog").json()}
    assert kinds["k-calc"] == "calculator" and all(kinds.values())


def test_changes_survive_restart(client, config, tmp_path):
    from agent.config import Config
    client.post("/api/apps", json={"key": "k-notepad"})
    assert [a["name"] for a in Config(config.path).apps] == [a["name"] for a in config.apps]
