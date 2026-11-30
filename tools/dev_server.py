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
from tests import fakes  # noqa: E402


class DemoLauncher(fakes.FakeLauncher):
    def icon_png(self, target):
        colors = {"spotify:": (30, 215, 96), "explorer.exe": (255, 200, 60), "calc.exe": (90, 160, 255)}
        if target not in colors:
            return None
        img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        ImageDraw.Draw(img).ellipse([2, 2, 29, 29], fill=colors[target])
        out = io.BytesIO()
        img.save(out, "PNG")
        return out.getvalue()


class DemoMdns:
    def snapshot(self):
        return {"active": True, "hostname": "notebook.local", "ips": ["192.168.0.20"], "error": None}


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8799
    config = Config(Path(tempfile.mkdtemp()) / "config.json")
    media = fakes.FakeMedia()
    media.playing = {"supported": True, "available": True, "title": "Faixa de demonstração",
                     "artist": "Artista (simulado)", "app": "Spotify", "status": "playing"}
    services = Services(audio=fakes.FakeAudio(level=45), display=fakes.FakeDisplay(level=70),
                        media=media, launcher=DemoLauncher(), system=fakes.FakeSystem(), slides=fakes.FakeSlides())
    config._data["token"] = "demo-token-nao-e-real"  # só no servidor de demonstração (loopback)
    pairing.private_ipv4s = lambda: ["192.168.0.20"]  # endereço fictício para as capturas
    print(f"http://127.0.0.1:{port}/#t={config.token}", flush=True)
    uvicorn.run(create_app(config, services, static_dir(), DemoMdns()), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
