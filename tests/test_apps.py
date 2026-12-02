import json

import pytest

from agent.config import Config
from agent.services.launcher import catalog_key
from tests.fakes import PNG


def names(res):
    return [a["name"] for a in res.json()]


def id_of(client, name):
    return next(a["id"] for a in client.get("/api/apps").json() if a["name"] == name)


# ---------- a lista é tudo o que o notebook sabe abrir (nada a "adicionar") ----------
def test_apps_lists_everything_the_notebook_can_open_at_once(client, services):
    res = client.get("/api/apps")
    assert res.status_code == 200
    assert names(res) == ["Bloco de Notas", "Calculadora", "Visual Studio Code"]  # catálogo inteiro, em ordem alfabética
    assert len(res.json()) == len(services.launcher.catalog())


def test_list_apps_never_exposes_targets(client):
    apps = client.get("/api/apps").json()
    for a in apps:
        assert set(a) == {"id", "name", "kind"}  # "kind" só escolhe o glifo genérico; nunca o alvo
    text = json.dumps(apps)
    assert "target" not in text and "calc.exe" not in text and "Code.lnk" not in text and "\\\\" not in text


def test_apps_kind_gives_a_generic_glyph_per_target(client):
    kinds = {a["name"]: a["kind"] for a in client.get("/api/apps").json()}
    assert kinds["Calculadora"] == "calculator"
    assert all(k and k.replace("-", "").isalpha() for k in kinds.values())  # só ids de glifo do sprite


def test_apps_require_token(anon):
    assert anon.get("/api/apps").status_code == 401
    assert anon.post("/api/apps/k-calc/launch").status_code == 401


# ---------- extras do config.json (sites, pastas) ----------
def test_config_extras_are_listed_with_the_other_apps(client, config):
    config._data["apps"] = [{"name": "Google", "target": "https://www.google.com"}]
    apps = client.get("/api/apps").json()
    assert "Google" in [a["name"] for a in apps]
    google = next(a for a in apps if a["name"] == "Google")
    assert google["id"] == catalog_key("https://www.google.com") and google["kind"] == "globe"
    assert [a["name"] for a in apps] == sorted([a["name"] for a in apps], key=str.lower)


def test_extra_that_duplicates_a_listed_app_is_not_repeated(client, config):
    config._data["apps"] = [{"name": "Minha calc", "target": "CALC.EXE"}]
    assert names(client.get("/api/apps")).count("Calculadora") == 1 and "Minha calc" not in names(client.get("/api/apps"))


def test_extra_can_be_launched(client, config, services):
    config._data["apps"] = [{"name": "Google", "target": "https://www.google.com"}]
    assert client.post(f"/api/apps/{id_of(client, 'Google')}/launch").status_code == 200
    assert services.launcher.opened == ["https://www.google.com"]


# ---------- abrir ----------
def test_launch_opens_the_target_resolved_on_the_notebook(client, services):
    assert client.post(f"/api/apps/{id_of(client, 'Calculadora')}/launch").status_code == 200
    assert services.launcher.opened == ["calc.exe"]


def test_launch_unknown_app_is_404(client, services):
    for bad in ["nao-existe", "0", "calc.exe", "cmd.exe%20calc", "%00"]:
        assert client.post(f"/api/apps/{bad}/launch").status_code == 404
    assert services.launcher.opened == []


def test_launch_failure_does_not_leak_paths(client, services):
    services.launcher.fail = True
    res = client.post(f"/api/apps/{id_of(client, 'Calculadora')}/launch")
    assert res.status_code == 500
    assert "calc" not in res.text.lower() and "\\" not in res.text


def test_client_cannot_inject_target(client, services):
    client.post(f"/api/apps/{id_of(client, 'Calculadora')}/launch", json={"target": "cmd.exe /c calc"})
    assert services.launcher.opened == ["calc.exe"]


def test_launch_reports_launched_or_activated(client, services):
    app_id = id_of(client, "Calculadora")
    assert client.post(f"/api/apps/{app_id}/launch").json() == {"ok": True, "action": "launched"}
    services.launcher.windows.add("calc.exe")  # já aberto: a janela existente é ativada, nada novo é aberto
    assert client.post(f"/api/apps/{app_id}/launch").json() == {"ok": True, "action": "activated"}
    assert services.launcher.opened == ["calc.exe"] and services.launcher.focused == ["calc.exe"]


# ---------- ícones ----------
def test_app_icon(client):
    res = client.get(f"/api/apps/{id_of(client, 'Bloco de Notas')}/icon")
    assert res.status_code == 200 and res.content == PNG and res.headers["content-type"] == "image/png"
    assert "max-age" in res.headers["cache-control"]  # o navegador guarda o ícone: reabrir o painel é instantâneo
    assert client.get(f"/api/apps/{id_of(client, 'Calculadora')}/icon").status_code == 404  # sem ícone: glifo genérico
    assert client.get("/api/apps/nao-existe/icon").status_code == 404
    assert client.get("/api/apps/..%5Cx/icon").status_code == 404


# ---------- recursos removidos ----------
@pytest.mark.parametrize("method,path", [
    ("get", "/api/environments"), ("post", "/api/environments"), ("post", "/api/environments/x/activate"),
    ("get", "/api/apps/catalog"), ("post", "/api/apps"), ("put", "/api/apps/order"),
    ("patch", "/api/apps/k-calc"), ("delete", "/api/apps/k-calc"),
])
def test_environments_and_manual_app_management_are_gone(client, path, method):
    assert getattr(client, method)(path).status_code in (404, 405)


# ---------- configuração ----------
def test_new_install_has_no_saved_apps_and_no_environments(tmp_path):
    cfg = Config(tmp_path / "config.json")
    assert cfg.apps == []
    saved = json.loads(cfg.path.read_text())
    assert saved["apps"] == [] and "environments" not in saved


def test_legacy_config_keeps_extras_without_ids_and_drops_environments(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({
        "port": 9000, "token": "abc",
        "apps": [{"id": "a1", "name": "Pasta", "target": "C:\\Estudo"}, {"name": "", "target": "x"}],
        "environments": [{"id": "e1", "name": "Estudo", "apps": ["a1"]}]}), encoding="utf-8")
    cfg = Config(path)
    assert cfg.port == 9000 and cfg.token == "abc"
    assert cfg.apps == [{"name": "Pasta", "target": "C:\\Estudo"}]
    saved = json.loads(path.read_text())
    assert "environments" not in saved and saved["apps"] == [{"name": "Pasta", "target": "C:\\Estudo"}]
