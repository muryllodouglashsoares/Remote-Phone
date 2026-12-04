"""Servidor de DESENVOLVIMENTO do painel, com serviços SIMULADOS (sem Windows).

Serve para trabalhar no layout e gerar capturas de tela. Nada aqui controla o computador de verdade.
Uso: python tools/dev_server.py [porta]   ->   http://127.0.0.1:<porta>/#t=<token impresso>
"""
import io
import sys
import tempfile
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw  # noqa: E402

from agent import pairing  # noqa: E402
from agent.app import create_app  # noqa: E402
from agent.config import Config  # noqa: E402
from agent.paths import static_dir  # noqa: E402
from agent.services import Services  # noqa: E402
from agent.services.shortcuts import PinnedShortcuts  # noqa: E402
from tests import fakes  # noqa: E402

DEMO_APPS = ["Visual Studio Code", "Firefox", "Git Bash", "Figma", "Spotify", "Calculadora", "Bloco de Notas",
             "Explorador de Arquivos", "Configurações", "Câmera", "Calendário", "Clipchamp", "Fotos", "Gravador de Voz",
             "Mapas", "Paint", "Relógio", "Xbox", "Word", "Excel", "PowerPoint", "OneNote", "Outlook", "Teams",
             "Discord", "Slack", "Notion", "OBS Studio", "VLC", "7-Zip", "Postman", "Docker Desktop", "Node.js",
             "Python 3.13", "PowerShell", "Terminal", "Gerenciador de Tarefas", "Editor do Registro", "WhatsApp",
             "Telegram", "Zoom", "Steam", "Epic Games", "Lightroom", "Photoshop", "Illustrator", "DaVinci Resolve"]


class DemoLauncher(fakes.FakeLauncher):
    """Catálogo grande (como um menu Iniciar de verdade) para ver a lista, a busca e os ícones sob demanda."""

    def __init__(self):
        super().__init__()
        self._catalog = [{"key": f"demo{i:03d}", "name": n, "target": f"C:\\Demo\\{n}.lnk"} for i, n in enumerate(DEMO_APPS)]

    def catalog(self):
        return [dict(c) for c in sorted(self._catalog, key=lambda c: c["name"].lower())]

    def icon_png(self, target, name=None):
        n = sum(map(ord, target))
        if n % 4 == 0:  # ~1/4 sem ícone real: mostra o glifo genérico
            return None
        color = ((n * 53) % 200 + 40, (n * 97) % 200 + 40, (n * 151) % 200 + 40)
        img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        ImageDraw.Draw(img).rounded_rectangle([2, 2, 29, 29], radius=8, fill=color)
        out = io.BytesIO()
        img.save(out, "PNG")
        return out.getvalue()


def demo_cover() -> bytes:
    """Capa simulada (gradiente + círculos): só para ver o layout."""
    img = Image.new("RGB", (640, 640))
    px = img.load()
    for y in range(640):
        for x in range(640):
            px[x, y] = (30 + x * 180 // 640, 20 + y * 60 // 640, 110 + (x + y) * 100 // 1280)
    d = ImageDraw.Draw(img)
    d.ellipse([140, 140, 500, 500], outline=(255, 255, 255), width=14)
    d.ellipse([250, 250, 390, 390], fill=(255, 220, 90))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88)
    return out.getvalue()


class DemoMdns:
    def snapshot(self):
        return {"active": True, "hostname": "notebook.local", "ips": ["192.168.0.20"], "error": None}


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8799
    config = Config(Path(tempfile.mkdtemp()) / "config.json")
    media = fakes.FakeMedia()
    media.playing = {"supported": True, "available": True, "title": "Faixa de demonstração",
                     "artist": "Artista (simulado)", "app": "Spotify", "status": "playing", "cover": "demo",
                     "timeline": {"duration_ms": 243000, "position_ms": 84000, "seekable": True}}  # posição fixa na simulação
    media.cover_data = (demo_cover(), "image/jpeg")
    launcher = DemoLauncher()
    services = Services(audio=fakes.FakeAudio(level=45), display=fakes.FakeDisplay(level=70),
                        media=media, launcher=launcher, system=fakes.FakeSystem(), slides=fakes.FakeSlides(),
                        shortcuts=PinnedShortcuts(launcher, exists=lambda path: False))  # só o menu Iniciar simulado
    config._data["token"] = "demo-token-nao-e-real"  # só no servidor de demonstração (loopback)
    pairing.private_ipv4s = lambda: ["192.168.0.20"]  # endereço fictício para as capturas
    print(f"http://127.0.0.1:{port}/#t={config.token}", flush=True)
    uvicorn.run(create_app(config, services, static_dir(), DemoMdns()), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
