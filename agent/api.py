"""Rotas autenticadas da API (/api). Toda rota exige o token, exceto /api/ping."""
import logging
import socket
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from agent import __version__
from agent.config import Config
from agent.errors import Unavailable
from agent.security import ConfirmationStore, DeviceRegistry, RateLimitedLog, token_matches
from agent.services import Services
from agent.services.launcher import app_kind

log = logging.getLogger("phone_remote.api")
_auth_log = RateLimitedLog()


class LevelIn(BaseModel):
    level: StrictInt | None = Field(default=None, ge=0, le=100)
    delta: StrictInt | None = Field(default=None, ge=-100, le=100)


class MuteIn(BaseModel):
    muted: bool | None = None


class MediaIn(BaseModel):
    action: Literal["play_pause", "next", "previous"]


class AppAddIn(BaseModel):
    model_config = ConfigDict(extra="forbid")  # caminhos/comandos enviados pelo celular são rejeitados
    key: str = Field(min_length=1, max_length=32)
    name: str | None = Field(default=None, max_length=40)


class AppRenameIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=40)


class EnvironmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=40)
    apps: list[str] | None = Field(default=None, max_length=200)


class EnvironmentCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=40)
    apps: list[str] = Field(default_factory=list, max_length=200)


class SlideIn(BaseModel):
    action: Literal["next", "previous"]


class ConfirmationIn(BaseModel):
    action: Literal["shutdown", "restart"]


class PowerIn(BaseModel):
    confirmation: str = Field(min_length=1, max_length=64)


class AppOrderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[str] = Field(max_length=200)


def resolve_level(body: LevelIn, current: int | None) -> int:
    if body.level is not None:
        return body.level
    if body.delta is not None and current is not None:
        return current + body.delta
    raise HTTPException(status_code=422, detail="Informe level ou delta.")


def _unavailable(exc: Unavailable, code: int = 503) -> HTTPException:
    return HTTPException(status_code=code, detail=str(exc))


def public_router() -> APIRouter:
    router = APIRouter()

    @router.get("/ping")
    def ping():
        return {"app": "phone-remote", "version": __version__}

    return router


def build_router(config: Config, services: Services, devices: DeviceRegistry,
                 confirmations: ConfirmationStore | None = None) -> APIRouter:
    confirmations = confirmations or ConfirmationStore()
    def require_token(request: Request, x_token: str = Header(default="")):
        if not token_matches(x_token, config.token):
            _auth_log.warning("auth", "Requisição com token inválido recusada.")
            raise HTTPException(status_code=401, detail="Token inválido.")
        devices.touch(request.client.host if request.client else "", request.headers.get("user-agent", ""))

    router = APIRouter(dependencies=[Depends(require_token)])

    @router.get("/status")
    def status():
        try:
            vol = services.audio.get()
        except Unavailable:
            vol = {"level": None, "muted": None}
        battery = services.system.battery()
        return {
            "volume": vol["level"],
            "muted": vol["muted"],
            "brightness": services.display.get(),
            "battery": battery["percent"] if battery else None,
            "charging": battery["charging"] if battery else None,
            "host": socket.gethostname(),
            "time": datetime.now().astimezone().isoformat(timespec="seconds"),  # hora local do notebook
            "version": __version__,
        }

    @router.post("/volume")
    def volume(body: LevelIn):
        try:
            level = resolve_level(body, services.audio.get()["level"] if body.level is None else None)
            services.audio.set_level(level)
            return services.audio.get()
        except Unavailable as exc:
            raise _unavailable(exc) from exc

    @router.post("/mute")
    def mute(body: MuteIn | None = None):
        try:
            services.audio.set_muted(body.muted if body else None)
            return services.audio.get()
        except Unavailable as exc:
            raise _unavailable(exc) from exc

    @router.post("/brightness")
    def brightness(body: LevelIn):
        current = services.display.get()
        if current is None:
            raise HTTPException(status_code=501, detail="Este monitor não permite controle de brilho.")
        try:
            return {"brightness": services.display.set(resolve_level(body, current))}
        except Unavailable as exc:
            raise _unavailable(exc, 501) from exc

    @router.post("/media")
    def media(body: MediaIn):
        try:
            services.media.press(body.action)
        except Unavailable as exc:
            raise _unavailable(exc) from exc
        return {"ok": True}

    def icon_response(data: bytes | None) -> Response:
        if data is None:
            raise HTTPException(status_code=404, detail="Sem ícone.")  # o painel usa o glifo genérico
        return Response(data, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})

    def app_list():
        # nunca expõe "target"; "kind" só escolhe o glifo genérico enquanto não há ícone real
        return [{"id": a["id"], "name": a["name"], "kind": app_kind(a["target"])} for a in config.apps]

    # ---------- ações do sistema ----------
    def audit(request: Request, action: str) -> None:
        log.info("Ação do sistema: %s (origem %s).", action, request.client.host if request.client else "?")

    @router.post("/system/lock")
    def system_lock(request: Request):
        audit(request, "lock")
        try:
            services.system.lock()
        except Unavailable as exc:
            raise _unavailable(exc) from exc
        return {"ok": True}

    @router.post("/system/sleep")
    def system_sleep(request: Request):
        audit(request, "sleep")
        try:
            services.system.sleep()
        except Unavailable as exc:
            raise _unavailable(exc) from exc
        return {"ok": True}

    @router.get("/system/screenshot")
    def system_screenshot(request: Request):
        audit(request, "screenshot")
        try:
            png = services.system.screenshot()
        except Unavailable as exc:
            raise _unavailable(exc) from exc
        return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})

    @router.post("/system/confirmation")
    def system_confirmation(body: ConfirmationIn):
        """Passo 1 de desligar/reiniciar: devolve um código de uso único, válido por poucos segundos."""
        return {"code": confirmations.issue(body.action), "expires_in": int(confirmations.TTL)}

    def power(request: Request, action: str, body: PowerIn):
        if not confirmations.consume(action, body.confirmation):
            raise HTTPException(status_code=409, detail="Confirmação ausente, expirada ou inválida.")
        audit(request, action)
        try:
            seconds = services.system.power(action)
        except Unavailable as exc:
            raise _unavailable(exc) from exc
        return {"ok": True, "seconds": seconds}

    @router.post("/system/shutdown")
    def system_shutdown(request: Request, body: PowerIn):
        return power(request, "shutdown", body)

    @router.post("/system/restart")
    def system_restart(request: Request, body: PowerIn):
        return power(request, "restart", body)

    @router.post("/system/cancel")
    def system_cancel(request: Request):
        audit(request, "cancel")
        try:
            return {"cancelled": services.system.cancel_power()}
        except Unavailable as exc:
            raise _unavailable(exc) from exc

    @router.post("/slides")
    def slides(body: SlideIn):
        try:
            services.slides.press(body.action)
        except Unavailable as exc:
            raise _unavailable(exc) from exc
        return {"ok": True}

    @router.get("/nowplaying")
    async def now_playing():
        """Faixa atual. Sem sessão de mídia: available=false (não é erro)."""
        return await services.media.now_playing()

    @router.get("/apps")
    def list_apps():
        return app_list()

    @router.get("/apps/catalog")
    def apps_catalog():
        """Apps que o notebook sabe abrir (menu Iniciar etc.). O celular escolhe por 'key'."""
        used = {a["target"].lower() for a in config.apps}
        return [{"key": c["key"], "name": c["name"], "added": c["target"].lower() in used,
                 "kind": app_kind(c["target"])} for c in services.launcher.catalog()]

    @router.get("/apps/catalog/{key}/icon")
    def catalog_icon(key: str):
        entry = next((c for c in services.launcher.catalog() if c["key"] == key), None)
        if entry is None:
            raise HTTPException(status_code=404, detail="Item não encontrado no catálogo.")
        return icon_response(services.launcher.icon_png(entry["target"]))

    @router.post("/apps")
    def add_app(body: AppAddIn):
        entry = next((c for c in services.launcher.catalog() if c["key"] == body.key), None)
        if entry is None:
            raise HTTPException(status_code=404, detail="Item não encontrado no catálogo.")
        try:
            config.add_app(body.name or entry["name"], entry["target"])
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return app_list()

    @router.put("/apps/order")
    def reorder_apps(body: AppOrderIn):
        try:
            config.reorder_apps(body.ids)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return app_list()

    @router.patch("/apps/{app_id}")
    def rename_app(app_id: str, body: AppRenameIn):
        try:
            found = config.rename_app(app_id, body.name)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not found:
            raise HTTPException(status_code=404, detail="App não encontrado.")
        return app_list()

    @router.delete("/apps/{app_id}")
    def delete_app(app_id: str):
        if not config.remove_app(app_id):
            raise HTTPException(status_code=404, detail="App não encontrado.")
        return app_list()

    @router.get("/apps/{app_id}/icon")
    def app_icon(app_id: str):
        target = config.app_target(app_id)
        if target is None:
            raise HTTPException(status_code=404, detail="App não encontrado.")
        return icon_response(services.launcher.icon_png(target))

    # ---------- ambientes: abrem um conjunto de apps JÁ cadastrados ----------
    @router.get("/environments")
    def list_environments():
        return config.environments

    @router.post("/environments")
    def create_environment(body: EnvironmentCreateIn):
        try:
            config.add_environment(body.name, body.apps)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return config.environments

    @router.delete("/environments/{env_id}")
    def delete_environment(env_id: str):
        if not config.remove_environment(env_id):
            raise HTTPException(status_code=404, detail="Ambiente não encontrado.")
        return config.environments

    @router.put("/environments/{env_id}")
    def edit_environment(env_id: str, body: EnvironmentIn):
        try:
            found = config.set_environment(env_id, body.name, body.apps)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not found:
            raise HTTPException(status_code=404, detail="Ambiente não encontrado.")
        return config.environments

    @router.post("/environments/{env_id}/activate")
    def activate_environment(env_id: str):
        env = next((e for e in config.environments if e["id"] == env_id), None)
        if env is None:
            raise HTTPException(status_code=404, detail="Ambiente não encontrado.")
        launched, skipped, failed, seen = [], [], [], set()
        by_id = {a["id"]: a for a in config.apps}
        for app_id in env["apps"]:
            app = by_id.get(app_id)
            if app is None or app["target"].lower() in seen:
                continue
            seen.add(app["target"].lower())
            if services.launcher.is_running(app["target"]):  # nunca abre outra instância: só traz a janela
                try:
                    services.launcher.focus(app["target"])
                except Exception:
                    log.exception("Falha ao ativar um app já aberto.")
                skipped.append(app["name"])
                continue
            try:
                services.launcher.open(app["target"])
                launched.append(app["name"])
            except Unavailable:
                failed.append(app["name"])
        log.info("Ambiente %r: %d aberto(s), %d já aberto(s), %d falha(s).",
                 env["name"], len(launched), len(skipped), len(failed))
        return {"launched": launched, "skipped": skipped, "failed": failed}

    @router.post("/apps/{app_id}/launch")
    def launch_app(app_id: str):
        target = config.app_target(app_id)
        if target is None:
            raise HTTPException(status_code=404, detail="App não encontrado.")
        try:
            action = services.launcher.open(target)  # abre maximizado ou ativa a janela já existente
        except Unavailable as exc:
            raise _unavailable(exc, 500) from exc
        return {"ok": True, "action": action or "launched"}

    return router
