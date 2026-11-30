import pytest

from agent.security import ConfirmationStore
from tests.fakes import PNG


def confirm(client, action):
    return client.post("/api/system/confirmation", json={"action": action}).json()["code"]


def test_lock_and_sleep(client, services):
    assert client.post("/api/system/lock").status_code == 200
    assert client.post("/api/system/sleep").status_code == 200
    assert services.system.calls == ["lock", "sleep"]


def test_screenshot_returns_png_without_storing(client, services):
    res = client.get("/api/system/screenshot")
    assert res.status_code == 200 and res.content == PNG
    assert res.headers["content-type"] == "image/png" and res.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("action", ["shutdown", "restart"])
def test_destructive_action_requires_confirmation(client, services, action):
    assert client.post(f"/api/system/{action}", json={}).status_code == 422  # sem código
    assert client.post(f"/api/system/{action}", json={"confirmation": "palpite"}).status_code == 409
    assert services.system.calls == []  # nada executado por um toque acidental
    res = client.post(f"/api/system/{action}", json={"confirmation": confirm(client, action)})
    assert res.status_code == 200 and res.json() == {"ok": True, "seconds": 10}
    assert services.system.calls == [action]


def test_confirmation_is_single_use(client, services):
    code = confirm(client, "shutdown")
    assert client.post("/api/system/shutdown", json={"confirmation": code}).status_code == 200
    assert client.post("/api/system/shutdown", json={"confirmation": code}).status_code == 409
    assert services.system.calls == ["shutdown"]


def test_confirmation_is_bound_to_its_action(client, services):
    code = confirm(client, "restart")
    assert client.post("/api/system/shutdown", json={"confirmation": code}).status_code == 409
    assert services.system.calls == []


def test_confirmation_only_for_destructive_actions(client):
    assert client.post("/api/system/confirmation", json={"action": "lock"}).status_code == 422


def test_confirmation_expires():
    now = [0.0]
    store = ConfirmationStore(clock=lambda: now[0])
    code = store.issue("shutdown")
    now[0] = ConfirmationStore.TTL + 1
    assert store.consume("shutdown", code) is False


def test_confirmation_store_is_bounded():
    store = ConfirmationStore()
    codes = [store.issue("shutdown") for _ in range(ConfirmationStore.MAX_PENDING + 5)]
    assert len(store._pending) == ConfirmationStore.MAX_PENDING
    assert store.consume("shutdown", codes[-1]) is True


def test_cancel_pending_shutdown(client, services):
    assert client.post("/api/system/cancel").json() == {"cancelled": True}
    assert services.system.calls == ["cancel"]


def test_failures_are_reported_not_hidden(client, services):
    services.system.fail = True
    assert client.post("/api/system/lock").status_code == 503
    assert client.get("/api/system/screenshot").status_code == 503
    code = confirm(client, "shutdown")
    assert client.post("/api/system/shutdown", json={"confirmation": code}).status_code == 503


def test_system_actions_require_token(anon):
    for method, path in [("post", "/api/system/lock"), ("post", "/api/system/shutdown"),
                         ("get", "/api/system/screenshot"), ("post", "/api/system/confirmation"),
                         ("post", "/api/system/cancel")]:
        assert getattr(anon, method)(path).status_code == 401


def test_destructive_actions_are_audited(client, caplog):
    import logging
    with caplog.at_level(logging.INFO, logger="phone_remote.api"):
        client.post("/api/system/shutdown", json={"confirmation": confirm(client, "shutdown")})
    assert any("shutdown" in r.getMessage() for r in caplog.records)
