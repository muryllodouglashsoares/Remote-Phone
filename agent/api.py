"""Rotas autenticadas da API (/api). Toda rota exige o token, exceto /api/ping."""
import logging
import re
import socket
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field, StrictInt

from agent import __version__
from agent.config import Config
from agent.errors import SeekNotSupported, Unavailable
from agent.security import ConfirmationStore, DeviceRegistry, RateLimitedLog, token_matches
from agent.services import Services
from agent.services.launcher import app_kind, catalog_key

log = logging.getLogger("phone_remote.api")
_auth_log = RateLimitedLog()


class LevelIn(BaseModel):
    level: StrictInt | None = Field(default=None, ge=0, le=100)
    delta: StrictInt | None = Field(default=None, ge=-100, le=100)


class MuteIn(BaseModel):
    muted: bool | None = None


class MediaIn(BaseModel):
    action: Literal["play_pause", "next", "previous"]


class SeekIn(BaseModel):
    position_ms: StrictInt = Field(ge=0, le=86_400_000)  # posição desejada, em ms desde o início da faixa


class SlideIn(BaseModel):
    action: Literal["next", "previous"]


class ConfirmationIn(BaseModel):
    action: Literal["shutdown", "restart"]


class PowerIn(BaseModel):
    confirmation: str = Field(min_length=1, max_length=64)


def resolve_level(body: LevelIn, current: int | None) -> int:
    if body.level is not None:
        return body.level
    if body.delta is not None and current is not None:
        return current + body.delta
    raise HTTPException(status_code=422, detail="Informe level ou delta.")


def _unavailable(exc: Unavailable, code: int = 503) -> HTTPException:
    return HTTPException(status_code=code, detail=str(exc))


def match_player_app(entries: list[dict], player: str | None) -> dict | None:
    """App do catálogo que corresponde ao nome do player da sessão de mídia ("Chrome" -> "Google Chrome").
    Procura o nome como palavra inteira (sem diferenciar caixa) e prefere o nome mais curto; sem
    correspondência clara, None: o painel mostra só o texto, nunca o logo de outro app."""
    if not player:
        return None
    pattern = re.compile(r"(?<![\w])" + re.escape(player.strip()) + r"(?![\w])", re.IGNORECASE)
    found = [e for e in entries if pattern.search(e["name"])]
    return min(found, key=lambda e: (len(e["name"]), e["name"].lower())) if found else None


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

    def app_entries() -> list[dict]:
        """Tudo o que o painel pode abrir: apps instalados (menu Iniciar), ferramentas básicas e os extras do
        config.json (sites, pastas). O id é derivado do alvo, que nunca sai do notebook."""
        items = services.launcher.catalog()
        known = {c["target"].lower() for c in items}
        extras = [{"key": catalog_key(a["target"]), "name": a["name"], "target": a["target"]}
                  for a in config.apps if a["target"].lower() not in known]
        return sorted(items + extras, key=lambda c: c["name"].lower())

    def app_entry(app_id: str) -> dict:
        entry = next((c for c in app_entries() if c["key"] == app_id), None)
        if entry is None:
            raise HTTPException(status_code=404, detail="App não encontrado.")
        return entry

    def app_target(app_id: str) -> str:
        return app_entry(app_id)["target"]

    def launch(target: str):
        try:
            action = services.launcher.open(target)  # abre maximizado ou ativa a janela já existente
        except Unavailable as exc:
            raise _unavailable(exc, 500) from exc
        return {"ok": True, "action": action or "launched"}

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
        """Faixa atual. Sem sessão de mídia: available=false (não é erro). `timeline` só existe se o player
        informa duração/posição; `app_id` (se o player é um app do catálogo) permite buscar o logo dele."""
        info = await services.media.now_playing()
        entry = match_player_app(app_entries(), info.get("app")) if info.get("available") else None
        return {**info, "app_id": entry["key"]} if entry else info

    @router.post("/nowplaying/seek")
    async def now_playing_seek(body: SeekIn):
        """Muda a posição da música (só players que permitem; senão 409)."""
        try:
            return {"position_ms": await services.media.seek(body.position_ms)}
        except SeekNotSupported as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except Unavailable as exc:
            raise _unavailable(exc) from exc

    @router.get("/nowplaying/cover")
    def now_playing_cover():
        """Capa da faixa atual (a consulta de /nowplaying informa o id quando há uma). Sem capa: 404."""
        cover = services.media.cover()
        if cover is None:
            raise HTTPException(status_code=404, detail="Sem capa.")
        data, mime = cover
        return Response(data, media_type=mime, headers={"Cache-Control": "no-store"})

    @router.get("/apps")
    def list_apps():
        # nunca expõe "target"; "kind" só escolhe o glifo genérico enquanto não há ícone real
        return [{"id": c["key"], "name": c["name"], "kind": app_kind(c["target"])} for c in app_entries()]

    @router.post("/apps/{app_id}/launch")
    def launch_app(app_id: str):
        return launch(app_target(app_id))

    @router.get("/apps/{app_id}/icon")
    def app_icon(app_id: str):
        entry = app_entry(app_id)
        return icon_response(services.launcher.icon_png(entry["target"], entry["name"]))

    # ---------- atalhos fixos da aba Controle ----------
    def pinned_target(shortcut_id: str) -> str:
        pinned = services.shortcuts.get(shortcut_id)
        if pinned is None:
            raise HTTPException(status_code=404, detail="Atalho não encontrado.")
        target = services.shortcuts.target(pinned)
        if target is None:
            raise HTTPException(status_code=404, detail=f"{pinned.name} não foi encontrado neste notebook.")
        return target

    @router.get("/shortcuts")
    def list_shortcuts():
        return services.shortcuts.items()

    @router.post("/shortcuts/{shortcut_id}/launch")
    def launch_shortcut(shortcut_id: str):
        return launch(pinned_target(shortcut_id))

    @router.get("/shortcuts/{shortcut_id}/icon")
    def shortcut_icon(shortcut_id: str):
        pinned = services.shortcuts.get(shortcut_id)
        name = pinned.name if pinned else None
        return icon_response(services.launcher.icon_png(pinned_target(shortcut_id), name))

    return router
