"""Gera os recursos web da identidade do Phone Remote a partir de packaging/favicon-source.png.

Saídas (todas em static/):
  favicon.ico            16/32/48/64 px: aba do navegador e Windows
  favicon.png            32x32: <link rel="icon">
  icon-192.png, icon-512.png            ícones do PWA (purpose "any", cantos transparentes)
  icon-maskable-512.png  ícone "maskable": preenchimento total preto, arte dentro da zona segura (80%)

NÃO gera o ícone da bandeja (static/icon-256.png) nem packaging/icon.ico (executável/instalador):
esses seguem em packaging/make_icon.py. Para trocar a arte: substitua favicon-source.png e rode
    python packaging/make_favicon.py
Depois troque o "?v=" dos links em static/index.html, static/pair.html e static/manifest.json
(cache do navegador).
"""
from pathlib import Path

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "packaging" / "favicon-source.png"
STATIC = ROOT / "static"
BLACK = (0, 0, 0, 255)


def tight_square(img: Image.Image) -> Image.Image:
    """Recorta a margem transparente e devolve um quadrado com a arte centralizada (sem distorcer)."""
    img = img.convert("RGBA")
    box = img.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    if box is None:
        raise SystemExit("favicon-source.png está totalmente transparente.")
    art = img.crop(box)
    side = max(art.size)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(art, ((side - art.width) // 2, (side - art.height) // 2))
    return canvas


def render(art: Image.Image, size: int) -> Image.Image:
    out = art.resize((size, size), Image.LANCZOS)
    if size <= 64:  # em tamanhos pequenos um leve realce mantém celular, notebook e Wi-Fi legíveis
        out = out.filter(ImageFilter.UnsharpMask(radius=0.8, percent=70, threshold=2))
    return out


def maskable(art: Image.Image, size: int, fill: float = 0.74) -> Image.Image:
    """Fundo preto até a borda; o ícone ocupa `fill` do lado, dentro da zona segura de qualquer máscara."""
    canvas = Image.new("RGBA", (size, size), BLACK)
    inner = round(size * fill)
    logo = art.resize((inner, inner), Image.LANCZOS)
    canvas.alpha_composite(logo, ((size - inner) // 2, (size - inner) // 2))
    return canvas


def main() -> None:
    art = tight_square(Image.open(SOURCE))
    render(art, 32).save(STATIC / "favicon.png", optimize=True)
    for size in (192, 512):
        render(art, size).save(STATIC / f"icon-{size}.png", optimize=True)
    maskable(art, 512).save(STATIC / "icon-maskable-512.png", optimize=True)
    big = render(art, 256)
    big.save(STATIC / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])
    print("gerado: favicon.ico, favicon.png, icon-192.png, icon-512.png, icon-maskable-512.png")


if __name__ == "__main__":
    main()
