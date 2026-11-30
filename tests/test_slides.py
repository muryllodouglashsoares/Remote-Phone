import pytest

from agent.services import slides as slides_module


@pytest.mark.parametrize("action", ["next", "previous"])
def test_slide_actions(client, services, action):
    assert client.post("/api/slides", json={"action": action}).json() == {"ok": True}
    assert services.slides.pressed == [action]


@pytest.mark.parametrize("body", [{"action": "first"}, {"action": ""}, {"action": 1}, {}, {"key": "F4"}])
def test_slide_rejects_anything_else(client, services, body):
    assert client.post("/api/slides", json=body).status_code == 422
    assert services.slides.pressed == []


def test_slides_use_presenter_keys(monkeypatch):
    sent = []
    monkeypatch.setattr(slides_module, "press_key", sent.append)
    slides_module.Slides().press("next")
    slides_module.Slides().press("previous")
    assert sent == [0x22, 0x21]  # Page Down / Page Up


def test_slides_unavailable_off_windows(client, services):
    from agent.errors import Unavailable

    def boom(_):
        raise Unavailable("Disponível apenas no Windows.")
    services.slides.press = boom
    assert client.post("/api/slides", json={"action": "next"}).status_code == 503
