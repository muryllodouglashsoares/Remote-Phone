"""E2E das melhorias do painel (matriz de apps, ambientes, hora, tela cheia, ícones) num Chromium headless.

Uso: python tools/dev_server.py 8799 > /tmp/dev.out &  ;  python tools/e2e_features.py /tmp/dev.out
O servidor de desenvolvimento deve estar recém-iniciado (ambientes começam vazios). Não faz parte da CI.
Tela cheia real, Wake Lock e barras do navegador só podem ser validados num Android físico.
"""
import json
import re
import sys
from datetime import datetime

from playwright.sync_api import sync_playwright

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
    pg.wait_for_selector(".tile")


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

    # ---- matriz de apps ----
    open_apps(pg)
    check("todos os apps visíveis de uma vez (sem paginação)", pg.locator(".tile").count() == 5
          and pg.evaluate("[...document.querySelectorAll('.tile')].every(t => { const r = t.getBoundingClientRect(); return r.bottom <= innerHeight && r.width > 0; })"))
    check("4 colunas no retrato de 360 px", pg.evaluate(
        "new Set([...document.querySelectorAll('.tile')].map(t => Math.round(t.getBoundingClientRect().left))).size") == 4)
    sizes = pg.evaluate("[...document.querySelectorAll('.tile')].map(t => { const r = t.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; })")
    check("cards com dimensões consistentes", len({tuple(s) for s in sizes}) == 1)
    check("área de toque >= 44 px", all(w >= 44 and h >= 44 for w, h in sizes))
    pg.wait_for_function("document.querySelectorAll('.tile-ic.real img').length >= 3")
    check("ícones reais exibidos", pg.locator(".tile-ic.real img").count() == 3)
    check("fallback é glifo genérico (não letra)", pg.locator(".tile-ic.generic svg").count() == 2
          and pg.locator(".tile-ic b").count() == 0 and pg.locator(".tile-ic.generic").count() == 2)
    check("nome do app continua visível", all(pg.locator(".tile").nth(i).inner_text().strip() for i in range(5)))
    launched = []
    pg.on("request", lambda r: launched.append(r.url) if r.url.endswith("/launch") else None)
    pg.click(".tile >> nth=2")
    pg.wait_for_timeout(300)
    check("toque abre direto, sem tela intermediária", len(launched) == 1 and pg.locator("#sheet:visible, #env-sheet:visible").count() == 0)
    check("tile dá retorno visual", pg.evaluate("document.querySelector('.tile.ok') !== null"))
    check("rolagem lateral inexistente na aba Apps", not overflow(pg))

    # ---- ambientes: vazio, discretos e logo após a matriz ----
    check("seção de ambientes abaixo da matriz", pg.evaluate(
        "document.querySelector('#envs-box').getBoundingClientRect().top >= document.querySelector('#tiles').getBoundingClientRect().bottom"))
    check("recolhida por padrão (discreta)", pg.locator("#envs-body").is_hidden()
          and pg.evaluate("document.querySelector('#envs-toggle').getBoundingClientRect().height") <= 56)
    check("sem contador nem ambientes fictícios", pg.locator("#envs-count").is_hidden() and pg.locator("#envs .chip").count() == 0)
    pg.click("#envs-toggle")
    check("estado vazio explica o que fazer", pg.locator("#envs-empty").is_visible() and "Nenhum ambiente" in pg.inner_text("#envs-empty"))
    check("nenhum Estudo/Aula/Descanso", not re.search(r"Estudo|Aula|Descanso", pg.inner_text("#envs-box")))

    pg.click("#env-new")
    pg.click("#env-save")
    check("criar sem nome é recusado com mensagem", "nome" in pg.inner_text("#toast").lower() and pg.locator("#env-sheet").is_visible())
    pg.fill("#env-name", "Trabalho")
    pg.click("#env-list li:nth-child(1)"); pg.click("#env-list li:nth-child(3)")
    pg.click("#env-save"); pg.wait_for_selector("#envs .chip")
    check("ambiente criado e listado", pg.locator("#envs .chip").count() == 1 and pg.inner_text("#envs-count") == "1")
    ran = []
    pg.on("request", lambda r: ran.append(r.url) if r.url.endswith("/activate") else None)
    pg.click("#envs .chip"); pg.wait_for_timeout(300)
    check("executar ambiente chama o servidor", len(ran) == 1 and "aberto" in pg.inner_text("#toast"))

    pg.click("#edit-toggle")
    check("edição mostra ambientes editáveis", pg.locator("#env-rows li").count() == 1 and pg.locator("#env-rows .del").count() == 1)
    pg.fill("#env-rows li input", "Foco"); pg.press("#env-rows li input", "Enter"); pg.wait_for_timeout(300)
    pg.click("#env-rows .chip")
    check("editar composição abre com os apps marcados", pg.locator("#env-list li[aria-checked=true]").count() == 2
          and pg.input_value("#env-name") == "Foco")
    pg.click("#env-list li:nth-child(2)"); pg.click("#env-save"); pg.wait_for_timeout(300)
    check("composição salva", "Apps (3)" in pg.inner_text("#env-rows li"))
    pg.click("#env-rows .del"); check("1º toque na lixeira só pede confirmação", pg.locator("#env-rows li").count() == 1)
    pg.click("#env-rows .del"); pg.wait_for_timeout(300)
    check("ambiente excluído", pg.locator("#env-rows li").count() == 0 and pg.locator("#envs-count").is_hidden())
    pg.click("#edit-toggle")
    pg.reload(); pg.wait_for_selector(".tile"); pg.click("#tab-apps") if pg.locator("#view-apps:visible").count() == 0 else None
    pg.wait_for_selector(".tile")
    check("exclusão persiste e continua vazio", pg.locator("#envs-count").is_hidden())
    check("preferência de seção aberta é lembrada", pg.locator("#envs-body").is_visible())

    # ---- muitos apps: tudo visível por rolagem, sem paginação, sem estouro ----
    many = [{"id": "m%03d" % i, "name": "App número %d" % i, "kind": "app-window"} for i in range(120)]
    pg.route("**/api/apps", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(many))
             if r.request.method == "GET" else r.continue_())
    pg.route("**/api/apps/m*/icon", lambda r: r.fulfill(status=404, body='{"detail":"Sem ícone."}', content_type="application/json"))
    pg.click("#tab-control"); pg.click("#tab-apps"); pg.wait_for_function("document.querySelectorAll('.tile').length === 120")
    check("120 apps cadastrados = 120 itens na matriz", pg.locator(".tile").count() == 120)
    pg.wait_for_timeout(600)
    check("sem rolagem lateral com 120 apps", not overflow(pg))
    check("ícones sem arquivo (404) ficam no glifo genérico", pg.locator(".tile-ic.generic svg").count() == 120)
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
    pg2.click("#tab-apps"); pg2.wait_for_selector(".tile")
    check("painel segue funcional no fallback", pg2.locator(".tile").count() == 5)

    # ---- orientação ----
    pg.set_viewport_size({"width": 780, "height": 360}); pg.wait_for_timeout(300)
    pg.click("#tab-apps"); pg.wait_for_selector(".tile")
    check("paisagem: trilho de abas e matriz sem estouro", not overflow(pg) and pg.evaluate("getComputedStyle(document.querySelector('.tabs')).flexDirection") == "column")
    cols = pg.evaluate("new Set([...document.querySelectorAll('.tile')].map(t => Math.round(t.getBoundingClientRect().left))).size")
    check("paisagem: mais colunas que no retrato", cols == 5)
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
    check("erro ao carregar mostra estado com nova tentativa", pg3.is_visible("#apps-retry") and pg3.locator(".tile").count() == 0
          and pg3.locator("#apps-loading:visible").count() == 0)
    pg3.unroute("**/api/apps"); pg3.click("#apps-retry"); pg3.wait_for_selector(".tile", timeout=10000)
    check("tentar de novo recupera a matriz", pg3.locator(".tile").count() == 5 and pg3.locator("#apps-error:visible").count() == 0)

    check("nenhum erro de JavaScript na página", not errors)
    b.close()

print("\n%d falha(s)" % len(failures))
sys.exit(1 if failures else 0)
