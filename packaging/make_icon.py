"""Gera todos os tamanhos da logo a partir de packaging/logo-source.jpg (fundo preto, logo ao centro).

Saídas:
  static/icon-512.png, icon-192.png  ícone do PWA e da tela inicial do celular (margem de segurança)
  static/icon-256.png                recorte justo, cantos arredondados: bandeja do Windows e icon.ico
  static/icon-64.png                 favicon da aba do navegador
  packaging/icon.ico                 ícone do executável e do instalador
Para trocar a logo, substitua logo-source.jpg e rode: python packaging/make_icon.py
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "packaging" / "logo-source.jpg"
BLACK = (0, 0, 0)


def logo_box(img: Image.Image) -> tuple[int, int, int, int]:
    """Caixa (x0, y0, x1, y1) da parte vermelha da logo, ignorando o brilho suave do fundo."""
    ys, xs = np.where(np.asarray(img)[:, :, 0] > 90)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def square(img: Image.Image, fill: float, size: int) -> Image.Image:
    """Quadrado centrado na logo, em que ela ocupa `fill` da largura (completa com preto fora da imagem)."""
    x0, y0, x1, y1 = logo_box(img)
    side = round(max(x1 - x0, y1 - y0) / fill)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    canvas = Image.new("RGB", (side, side), BLACK)
    canvas.paste(img, (side // 2 - cx, side // 2 - cy))
    return canvas.resize((size, size), Image.LANCZOS)


def rounded(img: Image.Image, radius: float = 0.22) -> Image.Image:
    scale, size = 4, img.width
    mask = Image.new("L", (size * scale, size * scale), 0)
    big = size * scale
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, big - 1, big - 1], radius=int(big * radius), fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask.resize((size, size), Image.LANCZOS))
    return out


def main() -> None:
    src = Image.open(SOURCE).convert("RGB")
    static = ROOT / "static"
    for size in (512, 192):  # a logo fica dentro dos 80% centrais: nenhum recorte "maskable" a corta
        square(src, 0.62, size).save(static / f"icon-{size}.png", optimize=True)
    tight = rounded(square(src, 0.86, 256))
    tight.save(static / "icon-256.png", optimize=True)
    rounded(square(src, 0.86, 64)).save(static / "icon-64.png", optimize=True)
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    tight.save(ROOT / "packaging" / "icon.ico", sizes=sizes)
    print("logo gerada: static/icon-{512,192,256,64}.png e packaging/icon.ico")


if __name__ == "__main__":
    main()
