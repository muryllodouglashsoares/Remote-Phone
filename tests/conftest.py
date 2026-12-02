
import pytest
from fastapi.testclient import TestClient

from agent.app import create_app
from agent.config import Config
from agent.paths import static_dir
from agent.services import Services
from agent.services.shortcuts import PinnedShortcuts
from tests import fakes

LAN = ("192.168.1.50", 50000)


@pytest.fixture
def config(tmp_path):
    return Config(tmp_path / "config.json")


@pytest.fixture
def services():
    launcher = fakes.FakeLauncher()

    # Nada de disco real: sem isso o resultado dependeria do que está instalado
    # na máquina (ex.: Firefox no runner do CI).
    shortcuts = PinnedShortcuts(launcher, exists=lambda path: False)

    return Services(
        audio=fakes.FakeAudio(),
        display=fakes.FakeDisplay(),
        media=fakes.FakeMedia(),
        launcher=launcher,
        system=fakes.FakeSystem(),
        slides=fakes.FakeSlides(),
        shortcuts=shortcuts,
    )


@pytest.fixture
def app(config, services):
    return create_app(config, services, static_dir())


@pytest.fixture
def client(app, config):
    """Cliente na rede local, já com o token correto."""
    with TestClient(
        app,
        client=LAN,
        headers={"X-Token": config.token}
    ) as c:
        yield c


@pytest.fixture
def anon(app):
    """Cliente na rede local, sem token."""
    with TestClient(app, client=LAN) as c:
        yield c
