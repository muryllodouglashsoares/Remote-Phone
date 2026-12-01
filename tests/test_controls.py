import pytest


def test_status_shape(client):
    data = client.get("/api/status").json()
    assert data["volume"] == 40 and data["muted"] is False
    assert data["brightness"] == 60 and data["battery"] == 80 and data["charging"] is True


def test_status_survives_missing_audio_and_brightness(client, services):
    services.audio.available = False
    services.display.level = None
    data = client.get("/api/status").json()
    assert data["volume"] is None and data["muted"] is None and data["brightness"] is None


# ----- volume -----
def test_volume_set_level(client, services):
    assert client.post("/api/volume", json={"level": 70}).json() == {"level": 70, "muted": False}
    assert services.audio.level == 70


def test_volume_delta_and_clamp(client, services):
    client.post("/api/volume", json={"delta": 5})
    assert services.audio.level == 45
    client.post("/api/volume", json={"delta": -100})
    assert services.audio.level == 0


def test_raising_volume_unmutes(client, services):
    services.audio.muted = True
    client.post("/api/volume", json={"level": 30})
    assert services.audio.muted is False


@pytest.mark.parametrize("body", [{"level": -1}, {"level": 101}, {"level": "abc"}, {"level": 5.5},
                                  {"level": True}, {"delta": 500}, {}, {"level": None}])
def test_volume_rejects_invalid_values(client, services, body):
    assert client.post("/api/volume", json=body).status_code == 422
    assert services.audio.level == 40


def test_volume_without_audio_device(client, services):
    services.audio.available = False
    assert client.post("/api/volume", json={"level": 10}).status_code == 503


def test_mute_toggle_and_explicit(client):
    assert client.post("/api/mute").json()["muted"] is True  # sem corpo: alterna
    assert client.post("/api/mute").json()["muted"] is False
    assert client.post("/api/mute", json={"muted": True}).json()["muted"] is True
    assert client.post("/api/mute", json={"muted": True}).json()["muted"] is True  # idempotente
    assert client.post("/api/mute", json={"muted": "talvez"}).status_code == 422


# ----- brilho -----
def test_brightness_set_and_delta(client, services):
    assert client.post("/api/brightness", json={"level": 25}).json() == {"brightness": 25}
    client.post("/api/brightness", json={"delta": 10})
    assert services.display.level == 35


@pytest.mark.parametrize("body", [{"level": -5}, {"level": 150}, {"level": "x"}, {}])
def test_brightness_rejects_invalid_values(client, services, body):
    assert client.post("/api/brightness", json=body).status_code == 422
    assert services.display.level == 60


def test_brightness_unsupported_display_returns_501(client, services):
    services.display.level = None
    res = client.post("/api/brightness", json={"level": 50})
    assert res.status_code == 501
    assert "brilho" in res.json()["detail"]


# ----- mídia -----
@pytest.mark.parametrize("action", ["play_pause", "next", "previous"])
def test_media_actions(client, services, action):
    assert client.post("/api/media", json={"action": action}).status_code == 200
    assert services.media.pressed == [action]


@pytest.mark.parametrize("body", [{"action": "explode"}, {"action": ""}, {"action": 5}, {}])
def test_media_invalid_actions(client, services, body):
    assert client.post("/api/media", json=body).status_code == 422
    assert services.media.pressed == []


def test_status_carries_notebook_local_time_with_offset(client):
    """O painel exibe a hora do notebook sem consultar nada além do /status que já faz."""
    import re
    from datetime import datetime
    t = client.get("/api/status").json()["time"]
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d", t)
    assert abs((datetime.fromisoformat(t) - datetime.now().astimezone()).total_seconds()) < 5
