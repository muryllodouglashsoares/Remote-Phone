"""Teste ponta a ponta do painel num Chromium headless contra o servidor SIMULADO (tools/dev_server.py).

Uso: python tools/dev_server.py 8799 > /tmp/dev.out &  ;  python tools/e2e_panel.py /tmp/dev.out
Requer: pip install playwright (e um Chromium instalado). Não faz parte da CI.
"""
import sys

from playwright.sync_api import sync_playwright

url = open(sys.argv[1]).read().strip().splitlines()[0]
base = url.split("#")[0]
failures = []


def check(name, cond):
    print(("[ OK ] " if cond else "[FALHA] ") + name)
    if not cond:
        failures.append(name)


with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 390, "height": 780}, has_touch=True, is_mobile=True)
    pg = ctx.new_page()
    pg.goto(url)
    pg.wait_for_selector("#dot.on")
    check("token removido da barra de endereço", "#" not in pg.url and "token" not in pg.url)
    check("volume exibido", pg.inner_text("#vol-v") == "45")
    check("brilho exibido", pg.inner_text("#bri-v") == "70")

    pg.click("#vol-up"); pg.wait_for_timeout(300)
    check("+5 aumenta volume", pg.inner_text("#vol-v") == "50")
    pg.click("#mute"); pg.wait_for_timeout(300)
    check("mudo alterna", pg.get_attribute("#mute", "aria-pressed") == "true")

    pg.click("#tab-apps"); pg.wait_for_selector(".tile")
    check("5 apps listados", pg.locator(".tile").count() == 5)
    pg.click("#edit-toggle")
    pg.click("#rows li:nth-child(1) .down"); pg.wait_for_timeout(300)
    check("reordenar", pg.input_value("#rows li:nth-child(2) input") == "Spotify")
    pg.fill("#rows li:nth-child(1) input", "Web"); pg.press("#rows li:nth-child(1) input", "Enter")
    pg.click("#rows li:nth-child(3) input"); pg.wait_for_timeout(300)
    pg.click("#rows li:nth-child(1) .del"); check("1º toque pede confirmação", pg.locator(".del.confirm").count() == 1)
    pg.click("#rows li:nth-child(1) .del"); pg.wait_for_timeout(300)
    check("remover", pg.locator("#rows li").count() == 4)
    pg.click("#add-app"); pg.wait_for_selector("#sheet-list li .nm")
    pg.fill("#sheet-search", "bloco"); pg.click("#sheet-list li"); pg.wait_for_timeout(400)
    check("adicionar do catálogo", pg.locator("#rows li").count() == 5)
    pg.click("#edit-toggle"); pg.click(".tile >> nth=0"); pg.wait_for_timeout(200)

    pg.reload(); pg.wait_for_selector("#dot.on")
    check("última área é restaurada", pg.get_attribute("#tab-apps", "aria-selected") == "true")
    check("mudanças persistem após recarregar", pg.locator(".tile").count() == 5)

    pg2 = b.new_context().new_page()
    pg2.goto(base)
    pg2.wait_for_timeout(500)
    check("sem token: tela de pareamento", pg2.is_visible("#unpaired"))

    pg3 = b.new_context().new_page()
    pg3.goto(base + "#t=token-errado")
    pg3.wait_for_timeout(800)
    check("token inválido: volta ao pareamento e apaga o token", pg3.is_visible("#unpaired")
          and pg3.evaluate("localStorage.getItem('pr_token')") is None)
    b.close()

print("\n%d falha(s)" % len(failures))
sys.exit(1 if failures else 0)
