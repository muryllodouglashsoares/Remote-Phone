"""Ícone na bandeja do Windows (pystray) com o menu de controle do Phone Remote."""
import ctypes
import logging
import os
import webbrowser

from agent import autostart

log = logging.getLogger("phone_remote.tray")

MB_OK, MB_YESNO, MB_ICONINFO, MB_ICONERROR = 0x0, 0x4, 0x40, 0x10
IDYES = 6


def message_box(title: str, text: str, yes_no: bool = False, error: bool = False) -> bool:
    flags = (MB_YESNO if yes_no else MB_OK) | (MB_ICONERROR if error else MB_ICONINFO)
    return ctypes.windll.user32.MessageBoxW(0, text, title, flags) == IDYES


def make_icon(size: int = 64):
    """Mesmo desenho de static/icon.svg: fundo preto, anel e ponto vermelhos."""
    from PIL import Image, ImageDraw
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.23), fill=(10, 10, 11, 255))
    c, r, w = s / 2, s * 0.27, s * 0.063
    d.ellipse([c - r, c - r, c + r, c + r], outline=(240, 50, 60, 255), width=int(w))
    r2 = s * 0.083
    d.ellipse([c - r2, c - r2, c + r2, c + r2], fill=(240, 50, 60, 255))
    return img.resize((size, size), Image.LANCZOS)


class TrayApp:
    def __init__(self, config, services, server, data_dir, mdns=None):
        self.config, self.services, self.server, self.data_dir = config, services, server, data_dir
        self.mdns = mdns
        self._icon = None

    # ---------- ações ----------
    def _url(self, path: str = "") -> str:
        return f"http://127.0.0.1:{self.config.port}/{path}"

    def open_pairing(self, *_):
        webbrowser.open(self._url("pair.html"))

    def open_panel(self, *_):
        webbrowser.open(self._url(f"#t={self.config.token}&v=apps"))

    def open_config_dir(self, *_):
        os.startfile(self.data_dir)  # noqa: S606

    def toggle_autostart(self, *_):
        try:
            autostart.disable() if autostart.is_enabled() else autostart.enable()
        except OSError as exc:
            log.error("Falha ao alterar início automático: %s", exc)
            message_box("Phone Remote", "Não foi possível alterar o início automático.", error=True)

    def rotate_token(self, *_):
        if message_box("Phone Remote", "Desconectar todos os celulares e gerar um novo token?\n\n"
                       "Cada celular precisará ser pareado novamente pelo QR Code.", yes_no=True):
            self.config.rotate_token()
            self.open_pairing()

    def show_status(self, *_):
        message_box("Phone Remote", self.status_text(detailed=True))

    def quit(self, *_):
        log.info("Encerrando pelo menu da bandeja.")
        if self._icon:
            self._icon.stop()

    def launch_app(self, app_id: str):
        def run(*_):
            target = self.config.app_target(app_id)
            if target:
                try:
                    self.services.launcher.open(target)
                except Exception as exc:
                    log.warning("Falha ao abrir app pela bandeja: %s", exc)
        return run

    # ---------- menu ----------
    def status_text(self, detailed: bool = False) -> str:
        state = "ativo" if self.server.running else "parado"
        if not detailed:
            return f"Phone Remote: {state} (porta {self.config.port})"
        mdns = self.mdns.snapshot() if self.mdns else {"active": False, "hostname": None, "error": None}
        name = (f"ativo ({mdns['hostname']})" if mdns["active"]
                else f"indisponível ({mdns['error'] or 'iniciando'})")
        return (f"Serviço: {state}\nPorta: {self.config.port}\nNome fixo (mDNS): {name}\n"
                f"Pasta de dados: {self.data_dir}")

    def _app_items(self):
        import pystray
        apps = self.config.apps
        if not apps:
            yield pystray.MenuItem("Nenhum app configurado", None, enabled=False)
        for a in apps:
            yield pystray.MenuItem(a["name"], self.launch_app(a["id"]))

    def build_menu(self):
        import pystray
        item, menu = pystray.MenuItem, pystray.Menu
        return menu(
            item(lambda _: self.status_text(), self.show_status),
            menu.SEPARATOR,
            item("Abrir ou visualizar QR Code", self.open_pairing, default=True),
            item("Abrir painel de gerenciamento", self.open_panel),
            item("Apps", menu(self._app_items)),
            item("Abrir pasta de configurações", self.open_config_dir),
            item("Desconectar dispositivos (novo token)", self.rotate_token),
            menu.SEPARATOR,
            item(lambda _: ("Desativar início automático" if autostart.is_enabled()
                            else "Ativar início automático com o Windows"), self.toggle_autostart),
            menu.SEPARATOR,
            item("Sair do Phone Remote", self.quit),
        )

    def run(self) -> None:
        """Bloqueia até o usuário escolher Sair."""
        import pystray
        self._icon = pystray.Icon("PhoneRemote", make_icon(64), "Phone Remote", self.build_menu())
        self._icon.run()
