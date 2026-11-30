import json

from agent.config import Config


def env(client, env_id):
    return next(e for e in client.get("/api/environments").json() if e["id"] == env_id)


def id_of(config, name):
    return next(a["id"] for a in config.apps if a["name"] == name)


def test_default_environments_seeded(client, config):
    envs = client.get("/api/environments").json()
    assert [e["name"] for e in envs] == ["Estudo", "Aula", "Descanso"]
    assert env(client, "estudo")["apps"] == [id_of(config, "Navegador"), id_of(config, "Calculadora")]


def test_activate_opens_configured_apps_in_order(client, services):
    res = client.post("/api/environments/estudo/activate").json()
    assert res == {"launched": ["Navegador", "Calculadora"], "skipped": [], "failed": []}
    assert services.launcher.opened == ["https://www.google.com", "calc.exe"]


def test_activate_skips_apps_already_running(client, services):
    services.launcher.running.add("calc.exe")
    res = client.post("/api/environments/estudo/activate").json()
    assert res["launched"] == ["Navegador"] and res["skipped"] == ["Calculadora"]
    assert services.launcher.opened == ["https://www.google.com"]


def test_activate_never_opens_same_target_twice(client, config, services):
    dup = config.add_app("Google de novo", "https://www.google.com")
    client.put("/api/environments/estudo", json={"apps": [id_of(config, "Navegador"), dup]})
    client.post("/api/environments/estudo/activate")
    assert services.launcher.opened == ["https://www.google.com"]


def test_one_failure_does_not_abort_the_rest(client, services):
    services.launcher.fail_targets.add("https://www.google.com")
    res = client.post("/api/environments/estudo/activate").json()
    assert res["failed"] == ["Navegador"] and res["launched"] == ["Calculadora"]


def test_activate_unknown_environment_404(client, services):
    assert client.post("/api/environments/inexistente/activate").status_code == 404
    assert services.launcher.opened == []


def test_edit_environment_apps_and_name(client, config):
    ids = [id_of(config, "Spotify"), id_of(config, "Calculadora")]
    res = client.put("/api/environments/descanso", json={"name": "Relax", "apps": list(reversed(ids))})
    assert res.status_code == 200
    e = env(client, "descanso")
    assert e["name"] == "Relax" and e["apps"] == [id_of(config, "Spotify"), id_of(config, "Calculadora")]  # ordem da lista de apps


def test_edit_rejects_unknown_duplicate_or_arbitrary_input(client, config):
    before = client.get("/api/environments").json()
    ok = id_of(config, "Spotify")
    for body in ({"apps": ["nao-existe"]}, {"apps": [ok, ok]}, {"apps": ["calc.exe"]}, {"name": ""},
                 {"name": "x" * 41}, {"apps": [ok], "target": "cmd.exe"}, {"command": "calc"}):
        assert client.put("/api/environments/aula", json=body).status_code == 422, body
    assert client.get("/api/environments").json() == before
    assert client.put("/api/environments/novo", json={"name": "Novo"}).status_code == 404  # sem criar ambientes arbitrários


def test_removing_app_prunes_environments(client, config):
    nav = id_of(config, "Navegador")
    client.delete(f"/api/apps/{nav}")
    assert all(nav not in e["apps"] for e in client.get("/api/environments").json())


def test_persistence_and_legacy_config(tmp_path, client, config):
    client.put("/api/environments/aula", json={"apps": [id_of(config, "Spotify")]})
    assert Config(config.path).environments == config.environments
    legacy = tmp_path / "legacy.json"
    legacy.write_text(json.dumps({"apps": [{"name": "Spotify", "target": "spotify:"}]}), encoding="utf-8")
    envs = Config(legacy).environments
    assert [e["name"] for e in envs] == ["Estudo", "Aula", "Descanso"] and envs[2]["apps"]


def test_explicit_empty_environments_are_respected(tmp_path):
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"environments": []}), encoding="utf-8")
    assert Config(path).environments == []
