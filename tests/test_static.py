def test_panel_is_served_without_cache(anon):
    res = anon.get("/")
    assert res.status_code == 200 and "Phone Remote" in res.text
    assert res.headers["cache-control"] == "no-cache"


def test_panel_contains_no_secrets(anon, config):
    assert config.token not in anon.get("/").text


def test_element_ids_are_unique_across_html_and_script_markup():
    """Um id repetido faz `querySelector("#x")` achar o elemento errado (foi o que deixou o relógio do modo mesa em
    "--:--": o cabeçalho e o modo mesa usavam o mesmo id)."""
    import re
    from collections import Counter

    from agent.paths import static_dir

    root = static_dir()
    sources = [root / "index.html", *sorted((root / "js").glob("*.js"))]
    ids = Counter(m for p in sources for m in re.findall(r'(?<![\w-])id="([\w-]+)"', p.read_text(encoding="utf-8")))
    assert not [i for i, n in ids.items() if n > 1], ids


def test_desk_clock_is_painted_on_its_own_element():
    from agent.paths import static_dir

    desk = (static_dir() / "js" / "desk.js").read_text(encoding="utf-8")
    assert 'id="desk-clock"' in desk and '$("#desk-clock")' in desk


def test_logo_assets_exist_and_are_referenced_everywhere():
    """A logo vem de packaging/logo-source.jpg (packaging/make_icon.py); nada deve apontar para o ícone antigo."""
    import json

    from PIL import Image

    from agent.paths import static_dir
    from agent.tray import make_icon

    root = static_dir()
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    for icon in manifest["icons"]:
        path = root / icon["src"].lstrip("/")
        assert path.is_file() and "x".join(map(str, Image.open(path).size)) == icon["sizes"]
    html = (root / "index.html").read_text(encoding="utf-8")
    for ref in ("/icon-64.png", "/icon-192.png"):
        assert ref in html and (root / ref.lstrip("/")).is_file()
    assert not (root / "icon.svg").exists() and "icon.svg" not in html + json.dumps(manifest)
    assert make_icon(32).size == (32, 32)
