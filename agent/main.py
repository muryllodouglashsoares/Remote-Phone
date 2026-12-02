"""Ponto de entrada: servidor HTTP + ícone na bandeja (ou modo console para desenvolvimento)."""
import argparse
import logging
import shutil
import sys
import threading
import time
from pathlib import Path

from agent import __version__, diagnostics
from agent.app import create_app
from agent.config import Config
from agent.log import redactor, setup_logging
from agent.mdns import MdnsPublisher
from agent.paths import data_dir, static_dir
from agent.server import ServerThread
from agent.services import default_services
from agent.singleton import SingleInstance

log = logging.getLogger("phone_remote")


def migrate_legacy_config(new_path: Path, legacy_path: Path) -> bool:
    """Versões anteriores guardavam config.json na pasta do programa: copia (uma vez) o token e os apps."""
    if new_path.exists() or not legacy_path.exists():
        return False
    new_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(legacy_path, new_path)
    return True


def _legacy_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def warm_icons(services, config) -> None:
    """Extrai em segundo plano os ícones de tudo o que o painel lista: o 1º acesso já os encontra prontos."""
    def run():
        try:
            targets = [c["target"] for c in services.launcher.catalog()] + [a["target"] for a in config.apps]
            services.launcher.warm_icons(targets + services.shortcuts.targets())
        except Exception:
            log.exception("Falha ao preparar os ícones.")
    threading.Thread(target=run, name="icon-warmup-start", daemon=True).start()


def _fatal(title_text: str, console: bool) -> None:
    log.error(title_text)
    if console:
        print(title_text)
    elif sys.platform == "win32":
        from agent.tray import message_box
        message_box("Phone Remote", title_text, error=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="phone-remote")
    parser.add_argument("--diagnose", action="store_true", help="testa as integrações com o Windows")
    parser.add_argument("--console", action="store_true", help="sem bandeja, logs no terminal (dev)")
    parser.add_argument("--background", action="store_true", help="usado pelo início automático")
    parser.add_argument("--check-bundle", action="store_true", help="verifica se o painel está embutido")
    parser.add_argument("--version", action="store_true")
    args = parser.parse_args(argv)
    if args.version:
        print(__version__)
        return 0

    if args.check_bundle:
        ok = (static_dir() / "index.html").is_file()
        print("painel embutido: OK" if ok else "painel embutido: AUSENTE")
        return 0 if ok else 1

    home = data_dir()
    setup_logging(home / "logs", console=args.console or args.diagnose)
    if migrate_legacy_config(home / "config.json", _legacy_dir() / "config.json"):
        log.info("Configuração anterior migrada para %s.", home)
    config = Config(home / "config.json")
    redactor.add_secret(config.token)
    config.add_token_listener(redactor.add_secret)
    services = default_services(home)
    if args.diagnose:
        return diagnostics.run(services, config)
    if sys.platform != "win32" and not args.console:
        print("Este agente é para Windows (use --console apenas para desenvolvimento).")
        return 1

    single = SingleInstance()
    if not single.acquire():
        _fatal("O Phone Remote já está em execução (procure o ícone na bandeja).", args.console)
        return 0

    if sys.platform == "win32":  # capturas e posições corretas em telas com escala > 100%
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass

    log.info("Phone Remote %s iniciando.", __version__)
    mdns = MdnsPublisher(config.hostname, config.port)
    server = ServerThread(create_app(config, services, static_dir(), mdns), "0.0.0.0", config.port)
    if not server.start():
        _fatal(f"Não foi possível iniciar o servidor na porta {config.port}. "
               "Outro programa pode estar usando essa porta.", args.console)
        single.release()
        return 1

    mdns.start()
    warm_icons(services, config)
    try:
        if args.console:
            print(f"\nPhone Remote ativo na porta {config.port}.\n"
                  f"Para parear o celular abra http://127.0.0.1:{config.port}/pair.html neste computador.\n"
                  "Ctrl+C para sair.")
            while server.running:
                time.sleep(0.5)
        else:
            from agent.tray import TrayApp
            TrayApp(config, services, server, home, mdns).run()
    except KeyboardInterrupt:
        pass
    finally:
        mdns.stop()
        server.stop()
        single.release()
        log.info("Phone Remote encerrado.")
    return 0
