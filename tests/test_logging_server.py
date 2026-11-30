import logging
import socket
from logging.handlers import RotatingFileHandler

import httpx
import pytest

from agent.app import create_app
from agent.log import redactor, setup_logging
from agent.main import migrate_legacy_config
from agent.paths import static_dir
from agent.server import ServerThread
from agent.singleton import SingleInstance


@pytest.fixture
def logfile(tmp_path):
    path = setup_logging(tmp_path / "logs")
    yield path
    for h in list(logging.getLogger().handlers):
        if getattr(h, "_phone_remote", False):
            logging.getLogger().removeHandler(h)
            h.close()


def test_log_file_rotates(logfile):
    handler = next(h for h in logging.getLogger().handlers if isinstance(h, RotatingFileHandler))
    assert handler.maxBytes > 0 and handler.backupCount >= 1
    assert logfile.parent.name == "logs"


def test_tokens_and_pairing_urls_are_redacted(logfile):
    secret = "S3cretTokenValue-1234567890"
    redactor.add_secret(secret)
    log = logging.getLogger("phone_remote.test")
    log.warning("token puro: %s", secret)
    log.warning("url: http://192.168.0.9:8765/#t=%s&alt=x", "OutroValorQualquer")
    log.warning("query: /?token=abc123xyz")
    for h in logging.getLogger().handlers:
        h.flush()
    text = logfile.read_text(encoding="utf-8")
    assert secret not in text and "OutroValorQualquer" not in text and "abc123xyz" not in text
    assert "***" in text


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_server_starts_serves_and_stops(config, services):
    port = free_port()
    server = ServerThread(create_app(config, services, static_dir()), "127.0.0.1", port)
    assert server.start() is True and server.running
    res = httpx.get(f"http://127.0.0.1:{port}/api/ping", timeout=5)
    assert res.status_code == 200
    server.stop()
    assert not server.running
    with pytest.raises(httpx.TransportError):
        httpx.get(f"http://127.0.0.1:{port}/api/ping", timeout=1)


def test_server_reports_busy_port(config, services):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        server = ServerThread(create_app(config, services, static_dir()), "127.0.0.1",
                              busy.getsockname()[1])
        assert server.start(timeout=5) is False
        assert server.error is not None


def test_single_instance_non_windows_always_acquires():
    s = SingleInstance()
    assert s.acquire() is True
    s.release()


def test_legacy_config_migration(tmp_path):
    legacy, new = tmp_path / "old" / "config.json", tmp_path / "appdata" / "config.json"
    legacy.parent.mkdir()
    legacy.write_text('{"token": "keep-me"}', encoding="utf-8")
    assert migrate_legacy_config(new, legacy) is True
    assert "keep-me" in new.read_text()
    legacy.write_text('{"token": "other"}', encoding="utf-8")
    assert migrate_legacy_config(new, legacy) is False  # nunca sobrescreve
    assert "keep-me" in new.read_text()
