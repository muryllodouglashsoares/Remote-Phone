import json

from agent.services import Services
from agent.services.shortcuts import PINNED, PinnedShortcuts
from tests import fakes
from tests.fakes import PNG

ENV = {"LOCALAPPDATA": "C:\\Users\\x\\AppData\\Local", "ProgramFiles": "C:\\Program Files",
       "APPDATA": "C:\\Users\\x\\AppData\\Roaming"}


def make(installed=(), catalog=(), environ=ENV):
    launcher = fakes.FakeLauncher()
    launcher.catalog = lambda: [dict(c) for c in catalog]
    return PinnedShortcuts(launcher, exists=lambda p: p in installed, environ=environ)


def by_id(shortcuts, sid):
    return shortcuts.get(sid)


def test_fixed_set_and_order():
    assert [p.name for p in PINNED] == ["VS Code", "GitHub", "Firefox", "Git Bash", "Figma", "Spotify"]
    assert len({p.id for p in PINNED}) == 6


def test_installed_executable_wins_over_everything_else():
    exe = "C:\\Users\\x\\AppData\\Local\\Programs\\Microsoft VS Code\\Code.exe"
    s = make(installed={exe}, catalog=[{"key": "k", "name": "Visual Studio Code", "target": "C:\\x\\Code.lnk"}])
    assert s.target(by_id(s, "vscode")) == exe


def test_start_menu_finds_installs_in_unusual_folders():
    s = make(catalog=[{"key": "k", "name": "git bash", "target": "D:\\Menu\\Git Bash.lnk"}])  # nome sem diferenciar caixa
    assert s.target(by_id(s, "gitbash")) == "D:\\Menu\\Git Bash.lnk"


def test_start_menu_match_is_exact_not_partial():
    s = make(catalog=[{"key": "k", "name": "Firefox Private Browsing", "target": "C:\\x\\Private.lnk"}])
    assert s.target(by_id(s, "firefox")) is None  # "Firefox Private Browsing" não é o Firefox


def test_sites_and_protocols_are_the_fallback():
    s = make()
    assert s.target(by_id(s, "github")) == "https://github.com"
    assert s.target(by_id(s, "figma")) == "https://www.figma.com"
    assert s.target(by_id(s, "spotify")) == "spotify:"


def test_app_without_install_or_fallback_is_unavailable():
    s = make()
    for sid in ("vscode", "firefox", "gitbash"):
        assert s.target(by_id(s, sid)) is None
    available = {i["id"]: i["available"] for i in s.items()}
    assert available == {"vscode": False, "github": True, "firefox": False, "gitbash": False, "figma": True, "spotify": True}


def test_missing_environment_variable_skips_that_path_instead_of_guessing():
    seen = []
    launcher = fakes.FakeLauncher()
    launcher.catalog = lambda: []
    s = PinnedShortcuts(launcher, exists=lambda p: seen.append(p) or False, environ={"ProgramFiles": "C:\\PF"})
    s.target(by_id(s, "vscode"))
    assert seen == ["C:\\PF\\Microsoft VS Code\\Code.exe"]  # LOCALAPPDATA e ProgramFiles(x86) ausentes: ignorados


def test_items_never_expose_targets():
    exe = "C:\\Users\\x\\AppData\\Local\\Programs\\Microsoft VS Code\\Code.exe"
    items = make(installed={exe}).items()
    assert all(set(i) == {"id", "name", "kind", "available"} for i in items)
    assert "Code.exe" not in json.dumps(items) and "github.com" not in json.dumps(items)


def test_targets_lists_only_available_ones():
    assert make().targets() == ["https://github.com", "https://www.figma.com", "spotify:"]


def test_services_default_to_pinned_shortcuts_built_on_the_launcher():
    services = Services(audio=None, display=None, media=None, launcher=fakes.FakeLauncher(), system=None, slides=None)
    assert isinstance(services.shortcuts, PinnedShortcuts)
    assert [i["id"] for i in services.shortcuts.items()][:2] == ["vscode", "github"]


# ---------- API ----------
# O FakeLauncher só conhece "Visual Studio Code" no menu Iniciar: VS Code disponível; Firefox e Git Bash ausentes.
def test_list_shortcuts(client):
    res = client.get("/api/shortcuts")
    assert res.status_code == 200
    items = {i["id"]: i for i in res.json()}
    assert list(items) == ["vscode", "github", "firefox", "gitbash", "figma", "spotify"]
    assert items["vscode"]["available"] is True and items["firefox"]["available"] is False
    assert all(set(i) == {"id", "name", "kind", "available"} for i in items.values())
    assert "Code.lnk" not in res.text and "http" not in res.text


def test_launch_shortcut_uses_target_resolved_on_the_notebook(client, services):
    assert client.post("/api/shortcuts/vscode/launch").json() == {"ok": True, "action": "launched"}
    assert client.post("/api/shortcuts/github/launch").status_code == 200
    assert services.launcher.opened == ["C:\\Users\\x\\Code.lnk", "https://github.com"]


def test_launch_activates_existing_window(client, services):
    services.launcher.windows.add("C:\\Users\\x\\Code.lnk")
    assert client.post("/api/shortcuts/vscode/launch").json()["action"] == "activated"
    assert services.launcher.opened == []


def test_not_installed_gives_a_clear_message_and_opens_nothing(client, services):
    res = client.post("/api/shortcuts/firefox/launch")
    assert res.status_code == 404 and "Firefox" in res.json()["detail"] and "\\" not in res.text
    assert services.launcher.opened == []


def test_unknown_shortcut_is_404(client, services):
    for bad in ["nao-existe", "calc.exe", "..%5Cx", "%00"]:
        assert client.post(f"/api/shortcuts/{bad}/launch").status_code == 404
        assert client.get(f"/api/shortcuts/{bad}/icon").status_code == 404
    assert services.launcher.opened == []


def test_client_cannot_inject_target_into_a_shortcut(client, services):
    client.post("/api/shortcuts/github/launch", json={"target": "cmd.exe /c calc"})
    assert services.launcher.opened == ["https://github.com"]


def test_launch_failure_does_not_leak_paths(client, services):
    services.launcher.fail = True
    res = client.post("/api/shortcuts/vscode/launch")
    assert res.status_code == 500 and "Code" not in res.text and "\\" not in res.text


def test_shortcut_icon(client, services):
    services.launcher.icon_png = lambda target, name=None: PNG if target.endswith("Code.lnk") else None
    res = client.get("/api/shortcuts/vscode/icon")
    assert res.status_code == 200 and res.content == PNG and res.headers["content-type"] == "image/png"
    assert client.get("/api/shortcuts/github/icon").status_code == 404   # site: glifo genérico
    assert client.get("/api/shortcuts/firefox/icon").status_code == 404  # não instalado


def test_shortcuts_require_token(anon):
    assert anon.get("/api/shortcuts").status_code == 401
    assert anon.post("/api/shortcuts/github/launch").status_code == 401
    assert anon.get("/api/shortcuts/github/icon").status_code == 401
