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
    """O favicon/PWA vem de packaging/favicon-source.png (packaging/make_favicon.py); a bandeja e o exe seguem em
    packaging/make_icon.py. Nada deve apontar para o ícone antigo."""
    import json

    from PIL import Image

    from agent.paths import static_dir
    from agent.tray import make_icon

    root = static_dir()
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    for icon in manifest["icons"]:
        path = root / icon["src"].split("?")[0].lstrip("/")
        assert path.is_file() and "x".join(map(str, Image.open(path).size)) == icon["sizes"]
    assert {i["purpose"] for i in manifest["icons"]} == {"any", "maskable"}
    html = (root / "index.html").read_text(encoding="utf-8")
    for ref in ("/favicon.ico", "/favicon.png", "/icon-192.png"):
        assert ref in html and (root / ref.lstrip("/")).is_file()
    assert not (root / "icon-64.png").exists() and "icon-64" not in html
    assert not (root / "icon.svg").exists() and "icon.svg" not in html + json.dumps(manifest)
    assert make_icon(32).size == (32, 32)


# ---------- favicon da página aberta pela bandeja ----------
PAGES = ("index.html", "pair.html")   # agent/tray.py abre /pair.html (clique) e /#t=...&v=apps (painel)


def _versions(text: str) -> set[str]:
    import re
    return set(re.findall(r"/(?:favicon\.ico|favicon\.png|icon-\w+(?:-\d+)?\.png|manifest\.json)\?v=(\w+)", text))


def test_tray_pages_are_the_ones_that_carry_the_favicon():
    from agent.paths import static_dir

    tray = (static_dir().parent / "agent" / "tray.py").read_text(encoding="utf-8")
    assert "pair.html" in tray and "v=apps" in tray   # se a bandeja abrir outra página, este teste avisa


def test_every_page_opened_by_the_tray_declares_the_new_favicon():
    from agent.paths import static_dir

    for name in PAGES:
        html = (static_dir() / name).read_text(encoding="utf-8")
        assert '<link rel="icon" href="/favicon.ico?v=' in html, name
        assert 'type="image/png" sizes="32x32" href="/favicon.png?v=' in html, name
        assert 'rel="apple-touch-icon" href="/icon-192.png?v=' in html, name


def test_favicon_files_have_the_requested_formats():
    from PIL import Image

    from agent.paths import static_dir

    root = static_dir()
    ico = Image.open(root / "favicon.ico")
    assert {(16, 16), (32, 32), (48, 48)} <= set(ico.info["sizes"])
    assert Image.open(root / "favicon.png").size == (32, 32)
    assert Image.open(root / "icon-192.png").size == (192, 192) and Image.open(root / "icon-512.png").size == (512, 512)
    maskable = Image.open(root / "icon-maskable-512.png").convert("RGBA")
    assert maskable.size == (512, 512) and maskable.getpixel((0, 0))[3] == 255   # sem cantos transparentes: preenche a máscara


def test_favicon_is_red_black_and_white_like_the_reference():
    from PIL import Image

    from agent.paths import static_dir

    img = Image.open(static_dir() / "icon-512.png").convert("RGBA")
    px = [p for p in img.getdata() if p[3] > 200]
    red = sum(1 for r, g, b, _ in px if r > 180 and g < 70 and b < 70)
    white = sum(1 for r, g, b, _ in px if min(r, g, b) > 200)
    dark = sum(1 for r, g, b, _ in px if max(r, g, b) < 40)
    assert red > 500 and white > 500 and dark > len(px) * 0.4
    assert img.getpixel((0, 0))[3] == 0   # cantos arredondados transparentes


def test_all_cache_busting_versions_match_so_the_old_icon_cannot_linger():
    from agent.paths import static_dir

    root = static_dir()
    versions = [_versions((root / n).read_text(encoding="utf-8")) for n in (*PAGES, "manifest.json")]
    assert all(len(v) == 1 for v in versions) and len(set().union(*versions)) == 1, versions


def test_favicon_resources_are_served_and_revalidated(anon):
    for url, kind in (("/favicon.ico?v=2", "image/"), ("/favicon.png?v=2", "image/png"), ("/icon-192.png?v=2", "image/png"),
                      ("/icon-512.png?v=2", "image/png"), ("/icon-maskable-512.png?v=2", "image/png"), ("/manifest.json?v=2", "json")):
        res = anon.get(url)
        assert res.status_code == 200 and kind in res.headers["content-type"], url
        assert res.headers["cache-control"] == "no-cache", url   # o navegador revalida: troca de arquivo aparece sem limpar cache
    assert anon.get("/pair.html").status_code == 200 and "/favicon.ico?v=" in anon.get("/pair.html").text


def test_there_is_no_service_worker_that_could_serve_the_old_icon():
    from agent.paths import static_dir

    root = static_dir()
    assert not list(root.glob("sw*.js")) and not list(root.glob("service-worker*.js"))
    assert "serviceWorker" not in "".join(p.read_text(encoding="utf-8") for p in (root / "js").glob("*.js"))


def test_tray_and_executable_icons_are_left_alone():
    from agent.paths import static_dir

    assert (static_dir() / "icon-256.png").is_file() and (static_dir().parent / "packaging" / "icon.ico").is_file()


# ---------- sprite de ícones (static/icons.svg) ----------
def _sprite_ids() -> set[str]:
    import re

    from agent.paths import static_dir

    return set(re.findall(r'<symbol id="(i-[\w-]+)"', (static_dir() / "icons.svg").read_text(encoding="utf-8")))


def _icons_used_by_the_panel() -> set[str]:
    """Todo id de ícone citado no HTML (`<use href>`) ou montado pelo JS (PR.icon("x"), `icons.svg#i-` + ..., icon: "x")."""
    import re

    from agent.paths import static_dir

    root = static_dir()
    used = set()
    for p in [*root.glob("*.html"), *(root / "js").glob("*.js")]:
        text = p.read_text(encoding="utf-8")
        used |= set(re.findall(r"icons\.svg#(i-[\w-]+)", text))
        for arg in re.findall(r"PR\.icon\(([^,)]*)", text):                      # PR.icon(s.charging ? "a" : "b", "fill")
            used |= {"i-" + n for n in re.findall(r'"([\w-]+)"', arg)}
        for arg in re.findall(r"icons\.svg#i-'\s*\+\s*\(([^)]*)\)", text):      # '...#i-' + (m ? "a" : "b")
            used |= {"i-" + n for n in re.findall(r'"([\w-]+)"', arg)}
        used |= {"i-" + n for n in re.findall(r'icon:\s*"([\w-]+)"', text)}        # system.js: ações do sistema
    return used


def test_every_icon_the_panel_references_exists_in_the_sprite():
    """Sem o sprite (ou sem um id) o botão aparece só com o fundo: <use href="/icons.svg#i-x"> falha em silêncio."""
    used = _icons_used_by_the_panel()
    assert len(used) >= 25 and not (used - _sprite_ids()), sorted(used - _sprite_ids())


def test_generic_glyphs_chosen_by_the_agent_exist_in_the_sprite():
    """app_kind() (apps) e PINNED (atalhos fixos) devolvem ids do sprite: se faltar um, o app sem ícone real fica em branco."""
    from agent.services import launcher as L
    from agent.services.shortcuts import PINNED

    kinds = {"app-window", *L._KIND_BY_EXE.values(), *L._KIND_BY_SCHEME.values(), "globe", "folder", *(p.kind for p in PINNED)}
    assert not {f"i-{k}" for k in kinds} - _sprite_ids()


def test_sprite_is_served_as_svg_without_cache(anon):
    res = anon.get("/icons.svg")
    assert res.status_code == 200 and res.headers["content-type"].startswith("image/svg+xml")
    assert res.headers["cache-control"] == "no-cache" and "<symbol" in res.text
