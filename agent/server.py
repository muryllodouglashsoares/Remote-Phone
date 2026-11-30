"""Servidor HTTP (uvicorn) em thread própria, para conviver com o ícone da bandeja."""
import logging
import threading
import time

import uvicorn

log = logging.getLogger("phone_remote.server")


class ServerThread:
    def __init__(self, app, host: str, port: int):
        self.host, self.port = host, port
        self._server = uvicorn.Server(uvicorn.Config(
            app, host=host, port=port, log_config=None, access_log=False, log_level="warning"))
        self._thread = threading.Thread(target=self._run, name="phone-remote-http", daemon=True)
        self.error: BaseException | None = None

    def _run(self) -> None:
        try:
            self._server.run()
        except BaseException as exc:  # uvicorn usa SystemExit quando a porta está ocupada
            self.error = exc
            log.error("Servidor encerrado com erro: %r", exc)

    def start(self, timeout: float = 10.0) -> bool:
        self._thread.start()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._server.started:
                log.info("Servidor ouvindo na porta %s.", self.port)
                return True
            if not self._thread.is_alive():
                return False
            time.sleep(0.05)
        return False

    @property
    def running(self) -> bool:
        return self._thread.is_alive() and self._server.started

    def stop(self, timeout: float = 5.0) -> None:
        self._server.should_exit = True
        self._thread.join(timeout)
        log.info("Servidor encerrado.")
