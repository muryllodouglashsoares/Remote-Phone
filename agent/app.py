"""Montagem da aplicação FastAPI: guarda de rede, rotas e painel estático."""
import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from agent import api, local
from agent.config import Config
from agent.mdns import MdnsPublisher
from agent.security import DeviceRegistry, RateLimitedLog, is_local_network
from agent.services import Services

log = logging.getLogger("phone_remote.app")
_net_log = RateLimitedLog()


class PanelFiles(StaticFiles):
    """Painel sempre revalidado: o celular nunca fica preso a uma versão antiga."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(config: Config, services: Services, static_dir: Path,
               mdns: MdnsPublisher | None = None) -> FastAPI:
    app = FastAPI(title="Phone Remote", docs_url=None, redoc_url=None, openapi_url=None)
    devices = DeviceRegistry()
    config.add_token_listener(devices.clear)  # trocar o token desconecta todos
    app.state.config, app.state.devices = config, devices

    @app.middleware("http")
    async def only_local_network(request: Request, call_next):
        host = request.client.host if request.client else ""
        if not is_local_network(host):
            _net_log.warning(host, "Acesso fora da rede local recusado (%s).", host)
            return JSONResponse({"detail": "Acesso permitido apenas na rede local."}, status_code=403)
        return await call_next(request)

    app.include_router(api.public_router(), prefix="/api")
    app.include_router(api.build_router(config, services, devices), prefix="/api")
    app.include_router(local.build_router(config, devices, mdns), prefix="/local")
    app.mount("/", PanelFiles(directory=static_dir, html=True), name="static")
    return app
