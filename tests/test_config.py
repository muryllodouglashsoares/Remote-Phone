import json

from agent.config import DEFAULT_PORT, Config


def test_first_run_generates_token_and_file(tmp_path):
    cfg = Config(tmp_path / "sub" / "config.json")
    assert len(cfg.token) >= 32 and cfg.port == DEFAULT_PORT
    assert json.loads(cfg.path.read_text())["token"] == cfg.token


def test_token_persists_across_restarts(tmp_path):
    first = Config(tmp_path / "config.json").token
    assert Config(tmp_path / "config.json").token == first


def test_corrupted_file_is_backed_up_and_recreated(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{ isto não é json", encoding="utf-8")
    cfg = Config(path)
    assert cfg.token and (tmp_path / "config.json.bad").exists()


def test_invalid_entries_are_dropped(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"port": "x", "apps": [{"name": "", "target": "a"}, 5,
                                                      {"name": "Ok", "target": "ok.exe"}]}), encoding="utf-8")
    cfg = Config(path)
    assert cfg.port == DEFAULT_PORT and [a["name"] for a in cfg.apps] == ["Ok"]
