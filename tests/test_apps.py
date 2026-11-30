import json

from agent.config import DEFAULT_APPS, Config


def test_list_apps_never_exposes_targets(client, config):
    apps = client.get("/api/apps").json()
    assert [a["name"] for a in apps] == [a["name"] for a in DEFAULT_APPS]
    for a in apps:
        assert set(a) == {"id", "name"}
    assert "target" not in json.dumps(apps) and "calc.exe" not in json.dumps(apps)


def test_launch_known_app_opens_its_configured_target(client, services, config):
    app = next(a for a in config.apps if a["name"] == "Calculadora")
    assert client.post(f"/api/apps/{app['id']}/launch").status_code == 200
    assert services.launcher.opened == ["calc.exe"]


def test_launch_unknown_app_is_404(client, services):
    for bad in ["nao-existe", "0", "calc.exe", "cmd.exe%20calc", "%00"]:
        assert client.post(f"/api/apps/{bad}/launch").status_code == 404
    assert services.launcher.opened == []


def test_launch_failure_does_not_leak_paths(client, services, config):
    services.launcher.fail = True
    res = client.post(f"/api/apps/{config.apps[0]['id']}/launch")
    assert res.status_code == 500
    assert "spotify" not in res.text.lower() and "\\" not in res.text


def test_client_cannot_inject_target(client, services, config):
    client.post(f"/api/apps/{config.apps[0]['id']}/launch", json={"target": "cmd.exe /c calc"})
    assert services.launcher.opened == [config.apps[0]["target"]]


def test_legacy_config_without_ids_is_migrated(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"port": 9000, "token": "abc",
                                "apps": [{"name": "A", "target": "a.exe"}]}), encoding="utf-8")
    cfg = Config(path)
    assert cfg.port == 9000 and cfg.token == "abc"
    assert cfg.apps[0]["id"] and json.loads(path.read_text())["apps"][0]["id"] == cfg.apps[0]["id"]
