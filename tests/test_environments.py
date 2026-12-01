import json

import pytest

from agent.config import MAX_ENVIRONMENTS, Config


def env(client, env_id):
    return next(e for e in client.get("/api/environments").json() if e["id"] == env_id)


def id_of(config, name):
    return next(a["id"] for a in config.apps if a["name"] == name)


def create(client, name, *app_ids):
    res = client.post("/api/environments", json={"name": name, "apps": list(app_ids)})
    assert res.status_code == 200, res.text
    return next(e for e in res.json() if e["name"] == name)["id"]


@pytest.fixture
def estudo(client, config):
    """Ambiente criado pelo usuário (nada é criado automaticamente)."""
    return create(client, "Estudo", id_of(config, "Navegador"), id_of(config, "Calculadora"))


# ---------- novas instalações começam sem ambientes ----------
def test_new_install_has_no_environments(client, tmp_path):
    assert client.get("/api/environments").json() == []
    fresh = Config(tmp_path / "fresh" / "config.json")
    assert fresh.environments == []
    assert json.loads(fresh.path.read_text())["environments"] == []  # o arquivo salvo também começa vazio


def test_no_predefined_environment_names_anywhere(client, config):
    names = {e["name"] for e in client.get("/api/environments").json()}
    assert not names & {"Estudo", "Aula", "Descanso"}


# ---------- criar / editar / excluir ----------
def test_create_environment(client, config):
    envs = client.post("/api/environments", json={"name": "  Foco   total ", "apps": [id_of(config, "Spotify")]}).json()
    assert [e["name"] for e in envs] == ["Foco total"]
    assert envs[0]["apps"] == [id_of(config, "Spotify")] and envs[0]["id"]


def test_create_orders_apps_by_app_list_and_allows_empty(client, config):
    ids = [id_of(config, "Calculadora"), id_of(config, "Spotify")]
    env_id = create(client, "Ordem", *ids)
    assert env(client, env_id)["apps"] == [id_of(config, "Spotify"), id_of(config, "Calculadora")]
    assert env(client, create(client, "Vazio"))["apps"] == []


def test_create_rejects_invalid_input(client, config):
    ok = id_of(config, "Spotify")
    for body in ({}, {"name": ""}, {"name": "   "}, {"name": "x" * 41}, {"name": "A", "apps": ["nao-existe"]},
                 {"name": "A", "apps": [ok, ok]}, {"name": "A", "apps": ["calc.exe"]},
                 {"name": "A", "target": "cmd.exe"}, {"name": "A", "command": "calc"}):
        assert client.post("/api/environments", json=body).status_code == 422, body
    assert client.get("/api/environments").json() == []


def test_environment_limit(client):
    for i in range(MAX_ENVIRONMENTS):
        create(client, f"E{i}")
    assert client.post("/api/environments", json={"name": "demais"}).status_code == 422
    assert len(client.get("/api/environments").json()) == MAX_ENVIRONMENTS


def test_edit_environment_apps_and_name(client, config, estudo):
    ids = [id_of(config, "Spotify"), id_of(config, "Calculadora")]
    res = client.put(f"/api/environments/{estudo}", json={"name": "Relax", "apps": list(reversed(ids))})
    assert res.status_code == 200
    e = env(client, estudo)
    assert e["name"] == "Relax" and e["apps"] == ids  # ordem da lista de apps


def test_edit_rejects_unknown_duplicate_or_arbitrary_input(client, config, estudo):
    before = client.get("/api/environments").json()
    ok = id_of(config, "Spotify")
    for body in ({"apps": ["nao-existe"]}, {"apps": [ok, ok]}, {"apps": ["calc.exe"]}, {"name": ""},
                 {"name": "x" * 41}, {"apps": [ok], "target": "cmd.exe"}, {"command": "calc"}):
        assert client.put(f"/api/environments/{estudo}", json=body).status_code == 422, body
    assert client.get("/api/environments").json() == before
    assert client.put("/api/environments/novo", json={"name": "Novo"}).status_code == 404  # PUT nunca cria


def test_invalid_edit_changes_nothing(client, config, estudo):
    before = env(client, estudo)
    assert client.put(f"/api/environments/{estudo}", json={"name": "Novo nome", "apps": ["x"]}).status_code == 422
    assert env(client, estudo) == before  # nome não foi aplicado pela metade


def test_delete_environment(client, estudo):
    assert client.delete(f"/api/environments/{estudo}").json() == []
    assert client.delete(f"/api/environments/{estudo}").status_code == 404
    assert client.post(f"/api/environments/{estudo}/activate").status_code == 404


def test_removing_app_prunes_environments(client, config, estudo):
    nav = id_of(config, "Navegador")
    client.delete(f"/api/apps/{nav}")
    assert nav not in env(client, estudo)["apps"]


# ---------- executar ----------
def test_activate_opens_configured_apps_in_order(client, services, estudo):
    res = client.post(f"/api/environments/{estudo}/activate").json()
    assert res == {"launched": ["Navegador", "Calculadora"], "skipped": [], "failed": []}
    assert services.launcher.opened == ["https://www.google.com", "calc.exe"]


def test_activate_skips_apps_already_running_and_brings_their_window_forward(client, services, estudo):
    services.launcher.running.add("calc.exe")
    services.launcher.windows.add("calc.exe")
    res = client.post(f"/api/environments/{estudo}/activate").json()
    assert res["launched"] == ["Navegador"] and res["skipped"] == ["Calculadora"]
    assert services.launcher.opened == ["https://www.google.com"]  # nenhuma segunda instância
    assert services.launcher.focused == ["calc.exe"]


def test_running_without_window_is_still_not_duplicated(client, services, estudo):
    services.launcher.running.add("calc.exe")  # aberto em segundo plano, sem janela
    res = client.post(f"/api/environments/{estudo}/activate").json()
    assert res["skipped"] == ["Calculadora"] and "calc.exe" not in services.launcher.opened


def test_activate_never_opens_same_target_twice(client, config, services, estudo):
    dup = config.add_app("Google de novo", "https://www.google.com")
    client.put(f"/api/environments/{estudo}", json={"apps": [id_of(config, "Navegador"), dup]})
    client.post(f"/api/environments/{estudo}/activate")
    assert services.launcher.opened == ["https://www.google.com"]


def test_one_failure_does_not_abort_the_rest(client, services, estudo):
    services.launcher.fail_targets.add("https://www.google.com")
    res = client.post(f"/api/environments/{estudo}/activate").json()
    assert res["failed"] == ["Navegador"] and res["launched"] == ["Calculadora"]


def test_activate_empty_environment_is_harmless(client, services):
    env_id = create(client, "Vazio")
    assert client.post(f"/api/environments/{env_id}/activate").json() == {"launched": [], "skipped": [], "failed": []}
    assert services.launcher.opened == []


def test_activate_with_all_apps_unavailable_reports_each(client, config, services):
    env_id = create(client, "Tudo", id_of(config, "Navegador"), id_of(config, "Calculadora"))
    services.launcher.fail = True
    res = client.post(f"/api/environments/{env_id}/activate").json()
    assert res == {"launched": [], "skipped": [], "failed": ["Navegador", "Calculadora"]}


def test_activate_unknown_environment_404(client, services):
    assert client.post("/api/environments/inexistente/activate").status_code == 404
    assert services.launcher.opened == []


# ---------- persistência e migração (sem perdas) ----------
def test_persistence(client, config, estudo):
    client.put(f"/api/environments/{estudo}", json={"apps": [id_of(config, "Spotify")]})
    client.post("/api/environments", json={"name": "Segundo"})
    reloaded = Config(config.path)
    assert reloaded.environments == config.environments and len(reloaded.environments) == 2


def test_legacy_config_without_environments_starts_empty(tmp_path):
    legacy = tmp_path / "legacy.json"
    legacy.write_text(json.dumps({"apps": [{"name": "Spotify", "target": "spotify:"}]}), encoding="utf-8")
    assert Config(legacy).environments == []


def test_previously_seeded_environments_are_preserved(tmp_path):
    """Usuários das versões anteriores já têm Estudo/Aula/Descanso salvos: nada é apagado na atualização."""
    path = tmp_path / "old.json"
    apps = [{"id": "a1", "name": "Spotify", "target": "spotify:"}, {"id": "a2", "name": "Navegador", "target": "x.exe"}]
    envs = [{"id": "estudo", "name": "Estudo", "apps": ["a2"]}, {"id": "descanso", "name": "Descanso", "apps": ["a1"]}]
    path.write_text(json.dumps({"apps": apps, "environments": envs}), encoding="utf-8")
    cfg = Config(path)
    assert cfg.environments == envs
    assert json.loads(path.read_text())["environments"] == envs  # e o arquivo continua igual
    assert cfg.remove_environment("estudo") and [e["id"] for e in cfg.environments] == ["descanso"]  # removíveis


def test_corrupt_environment_entries_are_dropped_but_valid_ones_kept(tmp_path):
    path = tmp_path / "c.json"
    apps = [{"id": "a1", "name": "A", "target": "a.exe"}]
    envs = [5, {"id": "e1", "name": "Ok", "apps": ["a1", "fantasma", "a1"]}, {"id": "e1", "name": "Dup"},
            {"id": "e2", "name": "  "}, {"name": "sem id"}]
    path.write_text(json.dumps({"apps": apps, "environments": envs}), encoding="utf-8")
    assert Config(path).environments == [{"id": "e1", "name": "Ok", "apps": ["a1"]}]


def test_explicit_empty_environments_are_respected(tmp_path):
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"environments": []}), encoding="utf-8")
    assert Config(path).environments == []


def test_invalid_environments_type_starts_empty(tmp_path):
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"environments": "estudo"}), encoding="utf-8")
    assert Config(path).environments == []
