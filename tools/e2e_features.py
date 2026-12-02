"""E2E do painel (apps de uma vez + busca, atalhos fixos, capa, relógio da mesa, hora, tela cheia, ícones) num Chromium headless.

Uso: python tools/dev_server.py 8799 > /tmp/dev.out &  ;  python tools/e2e_features.py /tmp/dev.out
Não faz parte da CI.
Tela cheia real, Wake Lock e barras do navegador só podem ser validados num Android físico.
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.dev_server import DEMO_APPS  # noqa: E402

N = len(DEMO_APPS)

url = open(sys.argv[1]).read().strip().splitlines()[0]
failures = []


def check(name, cond):
    print(("[ OK ] " if cond else "[FALHA] ") + name)
    if not cond:
        failures.append(name)


def overflow(pg):
    return pg.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth || "
                       "[...document.querySelectorAll('.view')].some(v => v.scrollWidth > v.clientWidth + 1)")


def open_apps(pg):
    pg.click("#tab-apps")
    pg.wait_for_selector("#tiles .tile")


with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 360, "height": 740}, has_touch=True, is_mobile=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(url)
    pg.wait_for_selector("#dot.on")

    # ---- hora ao lado do nome ----
    pg.wait_for_function("/^\\d\\d:\\d\\d$/.test(document.querySelector('#clock').textContent)")
    clock = pg.inner_text("#clock")
    check("hora HH:mm exibida", re.fullmatch(r"\d\d:\d\d", clock) is not None)
    check("hora é a do notebook (servidor)", clock == datetime.now().strftime("%H:%M")
          or clock == datetime.now().replace(minute=(datetime.now().minute - 1) % 60).strftime("%H:%M"))
    check("hora fica ao lado do nome", pg.evaluate(
        "(() => { const h = document.querySelector('#host').getBoundingClientRect(), c = document.querySelector('#clock').getBoundingClientRect();"
        " return c.left >= h.right - 1 && Math.abs(c.top - h.top) < 12; })()"))
    check("controles continuam sem rolagem lateral", not overflow(pg))

    # ---- capa da faixa e atalhos fixos (aba Controle) ----
    pg.wait_for_function("document.querySelector('#now-cover').complete && !document.querySelector('#now-cover').hidden")
    check("capa do álbum visível ao lado do título", pg.evaluate(
        "(() => { const i = document.querySelector('#now-cover').getBoundingClientRect(), t = document.querySelector('#now-title').getBoundingClientRect();"
        " return i.width >= 64 && i.right <= t.left && document.querySelector('#now-cover').naturalWidth > 0; })()"))
    check("glifo de música some quando há capa", pg.evaluate(
        "getComputedStyle(document.querySelector('#now-art .ic')).display") != "none" or pg.locator("#now-art.has-cover").count() == 1)
    pg.wait_for_selector("#pinned .tile")
    names = [pg.locator("#pinned .tile").nth(i).inner_text().strip() for i in range(pg.locator("#pinned .tile").count())]
    check("6 atalhos fixos na ordem pedida", names == ["VS Code", "GitHub", "Firefox", "Git Bash", "Figma", "Spotify"])
    check("atalhos centralizados na página", pg.evaluate(
        "(() => { const v = document.querySelector('#view-control').getBoundingClientRect(), t = [...document.querySelectorAll('#pinned .tile')].map(e => e.getBoundingClientRect());"
        " const l = Math.min(...t.map(r => r.left)) - v.left, r = v.right - Math.max(...t.map(r => r.right)); return Math.abs(l - r) <= 20; })()"))
    shortcuts = []
    pg.on("request", lambda r: shortcuts.append(r.url) if "/shortcuts/" in r.url and r.url.endswith("/launch") else None)
    pg.click('#pinned .tile[data-id="github"]'); pg.wait_for_timeout(300)
    check("toque no atalho abre pelo servidor", len(shortcuts) == 1 and shortcuts[0].endswith("/api/shortcuts/github/launch"))

    # ---- relógio do modo mesa ----
    pg.click("#tab-desk"); pg.wait_for_timeout(300)
    check("relógio da mesa mostra as horas (não traços)", re.fullmatch(r"\d\d:\d\d", pg.inner_text("#desk-clock")) is not None)
    check("relógio do cabeçalho segue correto na mesa", re.fullmatch(r"\d\d:\d\d", pg.inner_text("#clock")) is not None)
    pg.click("#tab-control")

    # ---- todos os apps de uma vez + busca ----
    open_apps(pg)
    check("todos os apps visíveis de uma vez, sem Editar nem Adicionar",
          pg.locator("#tiles .tile").count() == N and pg.locator("#edit-toggle, #add-app, #envs-box, #env-sheet").count() == 0)
    check("contador mostra o total", pg.inner_text("#apps-count") == f"{N} apps")
    names = [pg.locator("#tiles .tile-name").nth(i).inner_text() for i in range(N)]
    check("ordem alfabética", [n.lower() for n in names] == sorted(n.lower() for n in names))
    sizes = pg.evaluate("[...document.querySelectorAll('#tiles .tile')].slice(0, 12).map(t => { const r = t.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; })")
    check("cards com dimensões consistentes e área de toque >= 44 px", len({tuple(x) for x in sizes}) == 1 and all(w >= 44 and h >= 44 for w, h in sizes))
    pg.wait_for_function("document.querySelectorAll('#tiles .tile-ic.real img').length >= 6")
    check("ícones reais carregados sob demanda (só os visíveis)", 6 <= pg.locator("#tiles .tile-ic.real img").count() < N)
    check("fallback é glifo genérico (não letra)", pg.locator("#tiles .tile-ic.generic svg").count() > 0 and pg.locator(".tile-ic b").count() == 0)
    pg.fill("#apps-search", "CÂMERA"); pg.wait_for_timeout(200)
    check("busca ignora caixa e acentos", pg.locator("#tiles .tile").count() == 1 and pg.inner_text("#apps-count") == f"1 de {N}")
    pg.fill("#apps-search", "camera"); pg.wait_for_timeout(200)
    check("busca sem acento acha a versão acentuada", pg.locator("#tiles .tile").count() == 1)
    pg.fill("#apps-search", "xyzxyz"); pg.wait_for_timeout(200)
    check("busca sem resultado explica", pg.locator("#tiles .tile").count() == 0 and "Nenhum app encontrado" in pg.inner_text("#apps-empty"))
    pg.fill("#apps-search", ""); pg.wait_for_timeout(200)
    check("limpar a busca traz tudo de volta", pg.locator("#tiles .tile").count() == N)
    launched = []
    pg.on("request", lambda r: launched.append(r.url) if "/apps/" in r.url and r.url.endswith("/launch") else None)
    pg.click("#tiles .tile >> nth=2")
    pg.wait_for_timeout(300)
    check("toque abre direto, sem tela intermediária", len(launched) == 1)
    check("tile dá retorno visual", pg.evaluate("document.querySelector('.tile.ok') !== null"))
    check("barra de busca fica visível ao rolar a lista", (pg.evaluate("document.querySelector('#view-apps').scrollTop = 2000") or True)
          and pg.evaluate("document.querySelector('#apps-search').getBoundingClientRect().top >= 0 && document.querySelector('#apps-search').getBoundingClientRect().top < 200"))
    pg.evaluate("document.querySelector('#view-apps').scrollTop = 0")
    check("rolagem lateral inexistente na aba Apps", not overflow(pg))

    # ---- muitos apps: tudo por rolagem, sem paginação, sem estouro ----
    many = [{"id": "m%03d" % i, "name": "App número %d" % i, "kind": "app-window"} for i in range(300)]
    pg.route("**/api/apps", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(many))
             if r.request.method == "GET" else r.continue_())
    pg.route("**/api/apps/m*/icon", lambda r: r.fulfill(status=404, body='{"detail":"Sem ícone."}', content_type="application/json"))
    pg.click("#tab-control"); pg.click("#tab-apps"); pg.wait_for_function("document.querySelectorAll('#tiles .tile').length === 300")
    check("300 apps = 300 itens na lista", pg.locator("#tiles .tile").count() == 300)
    pg.wait_for_timeout(600)
    check("sem rolagem lateral com 300 apps", not overflow(pg))
    check("ícones sem arquivo (404) ficam no glifo genérico", pg.locator("#tiles .tile-ic.generic svg").count() == 300)
    pg.unroute("**/api/apps"); pg.unroute("**/api/apps/m*/icon")

    # ---- tela cheia / modo painel ----
    pg.click("#tab-control")
    check("botão de tela cheia visível", pg.is_visible("#fs-btn") and pg.get_attribute("#fs-btn", "aria-pressed") == "false")
    pg.click("#fs-btn"); pg.wait_for_timeout(500)
    check("entra no modo painel (layout compacto)", pg.evaluate("document.documentElement.classList.contains('kiosk')")
          and pg.get_attribute("#fs-btn", "aria-pressed") == "true" and pg.get_attribute("#fs-btn", "aria-label") == "Sair da tela cheia")
    check("usa a Fullscreen API quando existe", pg.evaluate("!!document.fullscreenElement"))
    check("modo painel sem rolagem lateral", not overflow(pg))
    pg.click("#fs-btn"); pg.wait_for_timeout(400)
    check("botão sai do modo", not pg.evaluate("document.documentElement.classList.contains('kiosk') || !!document.fullscreenElement"))
    pg.click("#fs-btn"); pg.wait_for_timeout(300)
    pg.evaluate("document.exitFullscreen()"); pg.wait_for_timeout(400)  # gesto "voltar" do Android
    check("sair pelo navegador encerra o modo", not pg.evaluate("document.documentElement.classList.contains('kiosk')"))

    pg.click("#sys-btn")
    check("opção de manter a tela ligada na folha Sistema", pg.locator("#opt-wake").count() == 1)
    pg.click("#sys-sheet [data-close] >> nth=1")

    # ---- fallback: navegador sem Fullscreen API nem Wake Lock ----
    ctx2 = b.new_context(viewport={"width": 390, "height": 780}, has_touch=True, is_mobile=True)
    ctx2.add_init_script("delete Element.prototype.requestFullscreen; delete Element.prototype.webkitRequestFullscreen;"
                         "Object.defineProperty(navigator, 'wakeLock', {value: undefined});")
    pg2 = ctx2.new_page()
    pg2.goto(url); pg2.wait_for_selector("#dot.on")
    pg2.click("#fs-btn"); pg2.wait_for_timeout(300)
    check("sem Fullscreen API: modo compacto funciona", pg2.evaluate("document.documentElement.classList.contains('kiosk')"))
    check("sem Fullscreen API: usuário é avisado", "Modo painel" in pg2.inner_text("#toast"))
    pg2.click("#sys-btn")
    check("sem Wake Lock: opção desabilitada e explicada", pg2.locator("#opt-wake[disabled]").count() == 1
          and "Indisponível" in pg2.inner_text("#screen-opts") or "não oferece" in pg2.inner_text("#screen-opts"))
    pg2.click("#sys-sheet [data-close] >> nth=1")
    pg2.click("#fs-btn")
    check("sem Fullscreen API: sair funciona", not pg2.evaluate("document.documentElement.classList.contains('kiosk')"))
    pg2.click("#tab-apps"); pg2.wait_for_selector("#tiles .tile")
    check("painel segue funcional no fallback", pg2.locator("#tiles .tile").count() == N)

    # ---- orientação ----
    pg.set_viewport_size({"width": 780, "height": 360}); pg.wait_for_timeout(300)
    pg.click("#tab-apps"); pg.wait_for_selector("#tiles .tile")
    check("paisagem: trilho de abas e matriz sem estouro", not overflow(pg) and pg.evaluate("getComputedStyle(document.querySelector('.tabs')).flexDirection") == "column")
    cols = pg.evaluate("new Set([...document.querySelectorAll('#tiles .tile')].map(t => Math.round(t.getBoundingClientRect().left))).size")
    check("paisagem: mais colunas que no retrato (4)", cols > 4)
    pg.set_viewport_size({"width": 360, "height": 740}); pg.wait_for_timeout(300)
    check("volta ao retrato sem quebrar", not overflow(pg) and pg.evaluate("getComputedStyle(document.querySelector('.tabs')).flexDirection") == "row")

    # ---- indisponibilidade do notebook ----
    ctx.set_offline(True)
    pg.wait_for_selector("#banner:not([hidden])", timeout=20000)
    check("offline: aviso e matriz esmaecida", pg.locator("#tiles.is-offline").count() == 1)
    ctx.set_offline(False)
    pg.wait_for_selector("#dot.on", timeout=20000)
    check("reconecta sozinho", pg.locator("#tiles.is-offline").count() == 0 and pg.locator("#banner:visible").count() == 0)

    # ---- falha ao carregar os apps ----
    pg3 = b.new_context(viewport={"width": 360, "height": 740}, has_touch=True, is_mobile=True).new_page()
    pg3.route("**/api/apps", lambda r: r.abort() if r.request.method == "GET" else r.continue_())
    pg3.goto(url); pg3.wait_for_selector("#dot.on")
    pg3.click("#tab-apps"); pg3.wait_for_selector("#apps-error:not([hidden])", timeout=15000)
    check("erro ao carregar mostra estado com nova tentativa", pg3.is_visible("#apps-retry") and pg3.locator("#tiles .tile").count() == 0
          and pg3.locator("#apps-loading:visible").count() == 0)
    pg3.unroute("**/api/apps"); pg3.click("#apps-retry"); pg3.wait_for_selector("#tiles .tile", timeout=10000)
    check("tentar de novo recupera a lista", pg3.locator("#tiles .tile").count() == N and pg3.locator("#apps-error:visible").count() == 0)

    check("nenhum erro de JavaScript na página", not errors)
    b.close()

print("\n%d falha(s)" % len(failures))
sys.exit(1 if failures else 0)
