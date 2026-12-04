"""Gera as capturas e GIFs de docs/media a partir do servidor SIMULADO (tools/dev_server.py).

As imagens mostram o painel real, mas com serviços simulados e dados fictícios (token e IP de demonstração).
Substitua por capturas do seu Android/Windows reais quando validar o produto.
Uso: python tools/dev_server.py 8799 > /tmp/dev.out &  ;  python tools/make_media.py /tmp/dev.out
"""
import io
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent.parent / "docs" / "media"
url = open(sys.argv[1]).read().strip().splitlines()[0]
base = url.split("#")[0]
PHONE = {"width": 390, "height": 780}


def to_img(png: bytes) -> Image.Image:
    return Image.open(io.BytesIO(png)).convert("RGB")


def gif(frames, name, ms=1100, scale=0.6):
    frames = [f.resize((round(f.width * scale), round(f.height * scale)), Image.LANCZOS) for f in frames]
    frames = [f.quantize(colors=96, method=Image.MEDIANCUT) for f in frames]
    frames[0].save(OUT / name, save_all=True, append_images=frames[1:], duration=ms, loop=0, optimize=True)


with sync_playwright() as p:
    b = p.chromium.launch()

    def phone(viewport=PHONE, view="control", fresh=True):
        ctx = b.new_context(viewport=viewport, device_scale_factor=2, is_mobile=True, has_touch=True)
        pg = ctx.new_page()
        pg.goto(f"{url}&v={view}")
        pg.wait_for_selector("#dot.on")
        pg.wait_for_timeout(700)
        return pg

    # ---- capturas estáticas
    pg = phone(); pg.wait_for_selector("#pinned .tile"); pg.wait_for_timeout(500); pg.screenshot(path=OUT / "controle-retrato.png")
    pg.click("#tab-apps"); pg.wait_for_selector("#tiles .tile"); pg.wait_for_timeout(500); pg.screenshot(path=OUT / "apps-retrato.png")
    pg.click("#tab-desk"); pg.click("#pomo-toggle"); pg.wait_for_timeout(1200); pg.screenshot(path=OUT / "mesa-retrato.png")
    land = {"width": 780, "height": 360}
    phone(land).screenshot(path=OUT / "controle-paisagem.png")
    phone(land, "desk").screenshot(path=OUT / "mesa-paisagem.png")

    # ---- GIF: controles
    pg = phone(); frames = [to_img(pg.screenshot())]
    for _ in range(3):
        pg.click("#vol-up"); pg.wait_for_timeout(350)
    frames.append(to_img(pg.screenshot()))
    pg.click("#mute"); pg.wait_for_timeout(350); frames.append(to_img(pg.screenshot()))
    pg.click("#bri-down"); pg.click("#bri-down"); pg.wait_for_timeout(350); frames.append(to_img(pg.screenshot()))
    pg.click("#tab-apps"); pg.wait_for_selector("#tiles .tile"); pg.wait_for_timeout(500); frames.append(to_img(pg.screenshot()))
    pg.click("#tiles .tile >> nth=1"); pg.wait_for_timeout(1300); frames.append(to_img(pg.screenshot()))  # o app usado sobe para "Mais utilizados"
    pg.click("#tab-desk"); pg.wait_for_timeout(500); frames.append(to_img(pg.screenshot()))
    gif(frames, "demo-controles.gif", scale=0.55)

    # ---- GIF: pareamento (página do notebook + celular), com token/IP fictícios
    desk_ctx = b.new_context(viewport={"width": 640, "height": 780}, device_scale_factor=1)
    desk = desk_ctx.new_page(); desk.goto("http://127.0.0.1:8799/pair.html"); desk.wait_for_selector("#qr svg")
    desk.wait_for_timeout(500)
    desk.screenshot(path=OUT / "pareamento-qr.png")
    left = to_img(desk.screenshot())
    new_phone = b.new_context(viewport=PHONE, device_scale_factor=1, is_mobile=True, has_touch=True).new_page()
    new_phone.goto(base); new_phone.wait_for_selector("#unpaired:not([hidden])")
    unpaired = to_img(new_phone.screenshot())
    new_phone.goto(url); new_phone.reload(); new_phone.wait_for_selector("#dot.on"); new_phone.wait_for_timeout(700)
    paired = to_img(new_phone.screenshot()); desk.wait_for_timeout(3500)
    left_done = to_img(desk.screenshot())

    def side(a, c):
        canvas = Image.new("RGB", (a.width + c.width + 20, max(a.height, c.height)), (10, 10, 11))
        canvas.paste(a, (0, 0)); canvas.paste(c, (a.width + 20, 0))
        return canvas
    blank = Image.new("RGB", (390, 780), (10, 10, 11))
    gif([side(left, blank), side(left, unpaired), side(left_done, paired)], "demo-pareamento.gif", ms=1800, scale=0.6)
    b.close()
print(*sorted(f.name for f in OUT.iterdir()), sep="\n")
