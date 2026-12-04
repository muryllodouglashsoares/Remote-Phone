"""Teste ponta a ponta do painel num Chromium headless contra o servidor SIMULADO (tools/dev_server.py).

Uso: python tools/dev_server.py 8799 > /tmp/dev.out &  ;  python tools/e2e_panel.py /tmp/dev.out
Requer: pip install playwright (e um Chromium instalado). Não faz parte da CI.
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.dev_server import DEMO_APPS  # noqa: E402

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

    pg.click("#tab-apps"); pg.wait_for_selector("#tiles .tile")
    total = pg.locator("#tiles .tile").count()
    check("todos os apps do notebook listados de uma vez", total == len(DEMO_APPS))
    check("aba Apps sem campo de busca", pg.locator("#apps-search, #view-apps input[type=search]").count() == 0)
    pg.click("#tiles .tile >> nth=0"); pg.wait_for_timeout(1300)
    check("app aberto sobe para 'Mais utilizados'", pg.locator("#tiles-top .tile").count() == 1)

    pg.reload(); pg.wait_for_selector("#dot.on")
    check("última área é restaurada", pg.get_attribute("#tab-apps", "aria-selected") == "true")
    check("lista completa após recarregar", pg.locator("#tiles .tile, #tiles-top .tile").count() == total)
    check("histórico de uso persiste após recarregar", pg.locator("#tiles-top .tile").count() == 1)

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
