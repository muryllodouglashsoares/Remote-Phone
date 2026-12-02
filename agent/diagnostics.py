"""Diagnóstico das integrações com o Windows (python -m agent --diagnose)."""
import asyncio
import sys

from agent.config import Config
from agent.errors import Unavailable
from agent.network import local_ip
from agent.paths import data_dir
from agent.services import Services


def run(services: Services, config: Config) -> int:
    print("Phone Remote — diagnóstico\n")
    failures = 0

    def check(name, fn):
        nonlocal failures
        try:
            print(f"[ OK ] {name}: {fn()}")
        except Exception as exc:
            failures += 1
            print(f"[FALHA] {name}: {type(exc).__name__}: {exc}")

    def brightness():
        value = services.display.get()
        if value is None:
            raise Unavailable("sem suporte (esperado em monitor externo/desktop; o painel oculta o controle)")
        return f"{value}%"

    def now_playing():
        info = asyncio.run(services.media.now_playing())
        if not info.get("supported"):
            raise Unavailable("biblioteca winrt ausente ou sistema sem sessão de mídia")
        return info if info.get("available") else "sem sessão de mídia ativa (abra um player para testar)"

    def screenshot():
        return f"{len(services.system.screenshot()) // 1024} KB (PNG em memória, nada é salvo)"

    def icon():
        data = services.launcher.icon_png("explorer.exe")
        if data is None:
            raise Unavailable("não foi possível extrair o ícone de explorer.exe")
        return f"{len(data)} bytes (PNG)"

    def apps():
        found = len(services.launcher.catalog()) + len(config.apps)
        if not found:
            raise Unavailable("nenhum app encontrado (esperado fora do Windows)")
        return f"{found} apps listados no painel"

    def shortcuts():
        items = services.shortcuts.items()
        return ", ".join(f"{s['name']}: {'ok' if s['available'] else 'NÃO ENCONTRADO'}" for s in items)

    def mdns():
        import zeroconf
        return f"zeroconf {zeroconf.__version__}"

    check("Sistema", lambda: f"{sys.platform}, Python {sys.version.split()[0]}")
    check("Pasta de dados", lambda: data_dir())
    check("Volume (pycaw)", services.audio.get)
    check("Brilho (screen_brightness_control)", brightness)
    check("Bateria (psutil)", lambda: services.system.battery() or "sem bateria")
    check("Faixa atual (winrt)", now_playing)
    check("Captura de tela (Pillow)", screenshot)
    check("Ícones de executáveis (Shell API)", icon)
    check("mDNS (zeroconf)", mdns)
    check("Rede local", local_ip)
    check("Apps do painel (menu Iniciar + extras)", apps)
    check("Atalhos fixos (aba Controle)", shortcuts)
    print(f"\n{failures} falha(s). Siga docs/VALIDACAO-MANUAL.md para testar do celular.")
    return 1 if failures else 0
