"""Valida a aba Controle (ícones + layout sem rolagem) num Chromium headless contra o servidor SIMULADO.

Uso: python tools/dev_server.py 8799 > /tmp/dev.out &  ;  (reinicie o servidor simulado antes: ele guarda volume/brilho)  python tools/e2e_controle.py /tmp/dev.out [pasta-de-capturas]
Requer: pip install playwright (e um Chromium instalado). Não faz parte da CI.
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

url = open(sys.argv[1]).read().strip().splitlines()[0]
base = url.split("#")[0]
shots = Path(sys.argv[2]) if len(sys.argv) > 2 else None
failures = []
# (largura, altura): retrato e paisagem de celulares reais; a altura já inclui as barras do navegador no modo normal
SIZES = [(320, 568), (360, 640), (360, 740), (375, 667), (390, 780), (412, 915), (430, 932),
         (568, 320), (640, 360), (740, 360), (667, 375), (780, 390), (915, 412)]


def check(name, cond, extra=""):
    print(("[ OK ] " if cond else "[FALHA] ") + name + ("" if cond else f"  {extra}"))
    if not cond:
        failures.append(name)


GEOM = """() => {
  const q = s => document.querySelector(s), box = e => { const b = e.getBoundingClientRect(); return {t: b.top, b: b.bottom, l: b.left, r: b.right}; };
  const v = q('#view-control'), vb = v.getBoundingClientRect(), o = {scroll: v.scrollHeight - v.clientHeight, view: {t: vb.top, b: vb.bottom, l: vb.left, r: vb.right}, el: {}};
  for (const id of ['#now-cover', '#seek', '#now-title', '#media-card', '#vol-card', '#bri-card', '#pinned']) { const e = q(id); o.el[id] = e && !e.hidden && e.offsetParent !== null ? box(e) : null; }
  o.tiles = [...document.querySelectorAll('#pinned .tile')].map(e => { const b = e.getBoundingClientRect(); return [Math.round(b.width), Math.round(b.height)]; });
  o.small = [...document.querySelectorAll('#view-control button, #view-control input[type=range]')].filter(e => e.offsetParent !== null).map(e => { const b = e.getBoundingClientRect(); return [e.id || e.className, Math.round(b.width), Math.round(b.height)]; }).filter(x => x[1] < 38 || x[2] < 38).filter(x => !/^seek-bar/.test(x[0]));
  o.names = [...document.querySelectorAll('#pinned .tile-name')].map(e => e.scrollWidth <= e.clientWidth + 1 && e.getBoundingClientRect().height < 30);
  o.hscroll = document.documentElement.scrollWidth > innerWidth || v.scrollWidth > v.clientWidth;
  return o; }"""

ICONS = """() => [...document.querySelectorAll('svg.ic use')].filter(u => u.closest('svg').getBoundingClientRect().width > 0 && getComputedStyle(u.closest('svg')).display !== 'none')
  .filter(u => { const b = u.getBBox(); return !(b.width > 0 || b.height > 0); }).map(u => u.getAttribute('href'))"""


def layout_ok(g, landscape, label):
    e, v = g["el"], g["view"]
    check(f"{label}: sem rolagem vertical", g["scroll"] <= 0, g["scroll"])
    check(f"{label}: sem rolagem lateral", not g["hscroll"])
    check(f"{label}: os 6 blocos visíveis", all(e[k] for k in ("#now-cover", "#seek", "#now-title", "#media-card", "#vol-card", "#bri-card", "#pinned")), e)
    if not all(e.values()):
        return
    inside = all(b["t"] >= v["t"] - 1 and b["b"] <= v["b"] + 1 and b["l"] >= v["l"] - 1 and b["r"] <= v["r"] + 1 for b in e.values())
    check(f"{label}: nada cortado ou fora da área", inside, {k: (round(b["t"]), round(b["b"])) for k, b in e.items()} | {"view": v})
    check(f"{label}: barra de progresso logo abaixo da capa", 0 <= e["#seek"]["t"] - e["#now-cover"]["b"] < 14, e["#seek"]["t"] - e["#now-cover"]["b"])
    check(f"{label}: título depois da barra", e["#now-title"]["t"] >= e["#seek"]["b"] - 1)
    check(f"{label}: atalhos logo abaixo do brilho", 0 <= e["#pinned"]["t"] - e["#bri-card"]["b"] < 24, e["#pinned"]["t"] - e["#bri-card"]["b"])
    order = ["#media-card", "#vol-card", "#bri-card", "#pinned"]
    check(f"{label}: ordem mídia > volume > brilho > atalhos", all(e[a]["b"] <= e[b]["t"] + 1 for a, b in zip(order, order[1:], strict=False)))
    if not landscape:
        check(f"{label}: capa > barra > título > mídia (retrato)", e["#now-title"]["b"] <= e["#media-card"]["t"] + 1)
    check(f"{label}: capa com tamanho útil (>= 88 px)", e["#now-cover"]["r"] - e["#now-cover"]["l"] >= 88)
    check(f"{label}: 6 atalhos, cada um com >= 44 px de largura", len(g["tiles"]) == 6 and all(w >= 44 and h >= 44 for w, h in g["tiles"]), g["tiles"])
    check(f"{label}: nomes dos atalhos sem estouro", all(g["names"]), g["names"])
    check(f"{label}: botões e alvos de toque >= 38 px", not g["small"], g["small"])


with sync_playwright() as p:
    b = p.chromium.launch()
    for kiosk in (False, True):
        for w, h in SIZES:
            landscape = w > h
            label = f"{'painel' if kiosk else 'normal'} {w}x{h}"
            ctx = b.new_context(viewport={"width": w, "height": h}, has_touch=True, is_mobile=True, device_scale_factor=2)
            pg = ctx.new_page()
            errors = []
            pg.on("pageerror", lambda e, errs=errors: errs.append(str(e)))
            pg.goto(url)
            pg.wait_for_selector("#dot.on")
            pg.wait_for_function("document.querySelector('#now-cover').complete && !document.querySelector('#now-cover').hidden && document.querySelectorAll('#pinned .tile').length === 6")
            if kiosk:
                pg.evaluate("document.documentElement.classList.add('kiosk')")
            pg.wait_for_timeout(500)
            layout_ok(pg.evaluate(GEOM), landscape, label)
            bad = pg.evaluate(ICONS)
            check(f"{label}: todos os ícones SVG desenhados", not bad, bad)
            check(f"{label}: sem erro de JavaScript", not errors, errors)
            if shots:
                shots.mkdir(exist_ok=True, parents=True)
                pg.screenshot(path=str(shots / f"{'painel' if kiosk else 'normal'}-{w}x{h}.png"))
            ctx.close()

    # ---- ícones nas outras áreas, na folha Sistema, no atalho de slides ----
    ctx = b.new_context(viewport={"width": 390, "height": 780}, has_touch=True, is_mobile=True)
    pg = ctx.new_page()
    pg.goto(url); pg.wait_for_selector("#dot.on")
    r = pg.request.get(base + "icons.svg")
    check("icons.svg é servido (200, image/svg+xml)", r.status == 200 and "image/svg+xml" in r.headers["content-type"])
    for tab in ("apps", "desk", "control"):
        pg.click(f"#tab-{tab}"); pg.wait_for_timeout(700)
        check(f"ícones desenhados na área {tab}", not pg.evaluate(ICONS), pg.evaluate(ICONS))
    pg.click("#sys-btn"); pg.wait_for_selector(".btn.act svg"); pg.wait_for_timeout(300)
    check("ícones da folha Sistema desenhados", not pg.evaluate(ICONS) and pg.locator(".btn.act svg").count() == 5)
    pg.click(".sheet [data-close]"); pg.click("#slides-btn"); pg.wait_for_timeout(300)
    check("ícones do controle de slides desenhados", not pg.evaluate(ICONS))
    pg.click("#slides-close")
    ctx.close()

    # ---- funcional ----
    ctx = b.new_context(viewport={"width": 390, "height": 780}, has_touch=True, is_mobile=True)
    pg = ctx.new_page()
    calls = []
    pg.on("request", lambda rq: calls.append((rq.method, rq.url.replace(base + "api/", "/"), rq.post_data)) if rq.method == "POST" else None)
    pg.goto(url); pg.wait_for_selector("#dot.on")
    pg.wait_for_selector("#pinned .tile"); pg.wait_for_function("!document.querySelector('#seek').hidden")
    vol0, bri0 = int(pg.inner_text("#vol-v")), int(pg.inner_text("#bri-v"))
    pg.click("#vol-up"); pg.wait_for_timeout(300)
    check("volume +5", int(pg.inner_text("#vol-v")) == vol0 + 5 and any(c[1] == "/volume" for c in calls))
    pg.click("#bri-down"); pg.wait_for_timeout(300)
    check("brilho -10", int(pg.inner_text("#bri-v")) == bri0 - 10 and any(c[1] == "/brightness" for c in calls))
    pg.click("#mute"); pg.wait_for_timeout(300)
    check("mudo alterna", pg.get_attribute("#mute", "aria-pressed") == "true")
    for act in ("previous", "play_pause", "next"):
        pg.click(f'[data-media="{act}"]'); pg.wait_for_timeout(150)
    check("controles de mídia enviam as 3 ações", {json.loads(c[2])["action"] for c in calls if c[1] == "/media"} == {"previous", "play_pause", "next"})
    sb = pg.locator("#seek-bar").bounding_box()
    check("barra de progresso habilitada", pg.is_enabled("#seek-bar"))
    pg.mouse.click(sb["x"] + sb["width"] * 0.75, sb["y"] + sb["height"] / 2); pg.wait_for_timeout(400)
    seeks = [json.loads(c[2])["position_ms"] for c in calls if c[1] == "/nowplaying/seek"]
    check("toque na barra envia posição (~75% de 4:03)", bool(seeks) and abs(seeks[-1] - 0.75 * 243000) < 15000, seeks)
    check("tempo atual e total exibidos", ":" in pg.inner_text("#seek-cur") and pg.inner_text("#seek-dur") == "04:03")
    for i in range(6):
        pg.locator("#pinned .tile").nth(i).click(); pg.wait_for_timeout(120)
    launched = [c[1] for c in calls if c[1].startswith("/shortcuts/")]
    check("6 atalhos chamam os destinos corretos", launched == [f"/shortcuts/{s}/launch" for s in ["vscode", "github", "firefox", "gitbash", "figma", "spotify"]], launched)
    pg.click("#tab-apps"); pg.wait_for_selector("#tiles .tile"); pg.click("#tab-desk"); pg.click("#tab-control")
    check("navegação Controle > Apps > Mesa > Controle", pg.get_attribute("#tab-control", "aria-selected") == "true")
    ctx.close()

    # ---- estados: nada tocando, sem suporte a mídia, sem brilho ----
    def mocked(now=None, no_bri=False, css=None, size=(390, 780)):
        ctx = b.new_context(viewport={"width": size[0], "height": size[1]}, has_touch=True, is_mobile=True)
        pg = ctx.new_page()
        if now is not None:
            pg.route("**/nowplaying", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(now)))
        if no_bri:
            def status(route):
                data = route.fetch().json(); data["brightness"] = None
                route.fulfill(status=200, content_type="application/json", body=json.dumps(data))
            pg.route("**/status", status)
        if css:
            def sheet(route):
                resp = route.fetch(); route.fulfill(response=resp, body=resp.text().replace("@supports (width:1cqw)", "@supports (width:1xyz)"))
            pg.route("**/app.css", sheet)
        pg.goto(url); pg.wait_for_selector("#dot.on"); pg.wait_for_timeout(900)
        return ctx, pg

    for name, now in (("nada tocando", {"supported": True, "available": False}), ("sem suporte a mídia", {"supported": False, "available": False})):
        for size in ((390, 780), (780, 390), (360, 640)):
            ctx, pg = mocked(now=now, size=size)
            g = pg.evaluate(GEOM)
            ok = g["scroll"] <= 0 and not g["hscroll"] and all(g["el"][k] for k in ("#media-card", "#vol-card", "#bri-card", "#pinned"))
            check(f"{name} {size[0]}x{size[1]}: mídia, volume, brilho e atalhos cabem sem rolagem", ok, (g["scroll"], g["el"]))
            check(f"{name} {size[0]}x{size[1]}: ícones desenhados", not pg.evaluate(ICONS))
            ctx.close()
    for size in ((390, 780), (780, 390)):
        ctx, pg = mocked(no_bri=True, size=size)
        g = pg.evaluate(GEOM)
        check(f"sem brilho no notebook {size[0]}x{size[1]}: sem rolagem, atalhos visíveis", g["scroll"] <= 0 and g["el"]["#pinned"] and g["el"]["#bri-card"] is None and g["el"]["#vol-card"], g)
        ctx.close()
    # navegador sem container queries: cai no layout simples, que rola mas não perde nenhum recurso
    for size in ((390, 780), (780, 390)):
        ctx, pg = mocked(css=True, size=size)
        g = pg.evaluate(GEOM)
        check(f"sem container queries {size[0]}x{size[1]}: todos os recursos presentes, sem rolagem lateral", all(g["el"].values()) and not g["hscroll"], g["el"])
        check(f"sem container queries {size[0]}x{size[1]}: barra logo abaixo da capa", 0 <= g["el"]["#seek"]["t"] - g["el"]["#now-cover"]["b"] < 14)
        ctx.close()
    b.close()

print(f"\n{len(failures)} falha(s)")
sys.exit(1 if failures else 0)
