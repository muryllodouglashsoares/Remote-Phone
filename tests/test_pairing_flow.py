import pytest
from fastapi.testclient import TestClient

from agent import pairing
from agent.app import create_app
from agent.config import Config
from agent.mdns import MdnsPublisher
from agent.paths import static_dir
from agent.security import DeviceRegistry, device_label


class FakeZeroconf:
    instances: list = []

    def __init__(self):
        self.registered, self.closed = [], False
        FakeZeroconf.instances.append(self)

    def register_service(self, info, allow_name_change=False):
        self.registered.append(info)

    def unregister_all_services(self):
        pass

    def close(self):
        self.closed = True


@pytest.fixture(autouse=True)
def reset_fake():
    FakeZeroconf.instances = []


def make_publisher(ips, conflicts=()):
    box = {"ips": ips}
    pub = MdnsPublisher("notebook", 8765, ips_provider=lambda: box["ips"], zeroconf_factory=FakeZeroconf,
                        conflict_check=lambda name, own: name in conflicts, interval=30)
    return pub, box


# ----- mDNS -----
def test_mdns_registers_name_and_addresses():
    pub, _ = make_publisher(["192.168.0.5"])
    pub.tick(now=1000)
    snap = pub.snapshot()
    assert snap["active"] and snap["hostname"] == "notebook.local" and snap["ips"] == ["192.168.0.5"]
    info = FakeZeroconf.instances[0].registered[0]
    assert info.server == "notebook.local." and info.port == 8765


def test_mdns_reregisters_when_ip_changes_and_closes_old():
    pub, box = make_publisher(["192.168.0.5"])
    pub.tick(now=1000)
    pub.tick(now=1010)  # nada mudou: não refaz
    assert len(FakeZeroconf.instances) == 1
    box["ips"] = ["10.0.0.7"]
    pub.tick(now=1020)
    assert len(FakeZeroconf.instances) == 2 and FakeZeroconf.instances[0].closed
    assert pub.snapshot()["ips"] == ["10.0.0.7"]


def test_mdns_reregisters_after_suspend():
    pub, _ = make_publisher(["192.168.0.5"])
    pub.tick(now=1000)
    pub.tick(now=1000 + 30 * 10)  # relógio saltou: o notebook dormiu
    assert len(FakeZeroconf.instances) == 2


def test_mdns_without_network_is_inactive_then_recovers():
    pub, box = make_publisher([])
    pub.tick(now=1000)
    assert not pub.snapshot()["active"] and pub.snapshot()["error"]
    box["ips"] = ["192.168.1.9"]
    pub.tick(now=1010)
    assert pub.snapshot()["active"]


def test_mdns_picks_alternative_name_on_hostname_conflict():
    pub, _ = make_publisher(["192.168.0.5"], conflicts={"notebook"})
    pub.tick(now=1000)
    assert pub.snapshot()["hostname"] == "notebook-2.local"


def test_mdns_failure_is_reported_not_raised():
    def boom():
        raise OSError("porta 5353 ocupada")

    pub = MdnsPublisher("notebook", 8765, ips_provider=lambda: ["192.168.0.5"], zeroconf_factory=boom,
                        conflict_check=lambda *_: False)
    pub.tick(now=1)
    assert not pub.snapshot()["active"] and "5353" in pub.snapshot()["error"]


# ----- pareamento -----
@pytest.fixture
def local(config, services, monkeypatch):
    monkeypatch.setattr(pairing, "private_ipv4s", lambda: ["192.168.0.20", "10.0.0.4"])
    pub, _ = make_publisher(["192.168.0.20"])
    pub.tick(now=1)
    app = create_app(config, services, static_dir(), pub)
    with TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 5000)) as c:
        yield c, app


def test_default_mode_is_fixed_name_with_ip_as_alternative(local, config):
    c, _ = local
    d = c.get("/local/pairing").json()
    assert d["mode"] == "name" and d["url"].startswith(f"http://notebook.local:8765/#t={config.token}")
    assert "alt=http%3A%2F%2F192.168.0.20%3A8765" in d["url"]


def test_ip_mode_and_interface_choice(local, config):
    c, _ = local
    d = c.get("/local/pairing?mode=ip&ip=10.0.0.4").json()
    assert d["mode"] == "ip" and d["url"].startswith(f"http://10.0.0.4:8765/#t={config.token}")
    assert "alt=http%3A%2F%2Fnotebook.local%3A8765" in d["url"]
    assert c.get("/local/pairing?mode=ip&ip=8.8.8.8").json()["ip"] == "192.168.0.20"  # IP arbitrário ignorado


def test_falls_back_to_ip_when_mdns_unavailable(config, services, monkeypatch):
    monkeypatch.setattr(pairing, "private_ipv4s", lambda: ["192.168.0.20"])
    app = create_app(config, services, static_dir(), None)
    with TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 1)) as c:
        d = c.get("/local/pairing?mode=name").json()
        assert d["mode"] == "ip" and d["mdns"]["active"] is False and "alt=" not in d["url"]


def test_rotate_token_disconnects_every_device(local, config, services):
    c, app = local
    old = config.token
    with TestClient(app, client=("192.168.1.50", 1), headers={"X-Token": old, "User-Agent":
                    "Mozilla/5.0 (Linux; Android 9; SM-J530G Build/PPR1) Chrome/90"}) as phone:
        assert phone.get("/api/status").status_code == 200
        shown = c.get("/local/pairing").json()["devices"]
        assert shown and shown[0]["label"] == "Android (SM-J530G)"
        res = c.post("/local/rotate-token", headers={"Origin": "http://127.0.0.1:8765"})
        assert res.status_code == 200 and config.token != old
        assert phone.get("/api/status").status_code == 401  # sessão anterior invalidada
        assert old not in res.text and config.token in res.json()["url"]
        assert c.get("/local/pairing").json()["devices"] == []
    with TestClient(app, client=("192.168.1.50", 1), headers={"X-Token": config.token}) as phone:
        assert phone.get("/api/status").status_code == 200


def test_rotate_token_only_from_notebook_and_same_origin(local, app, config):
    c, _ = local
    assert c.post("/local/rotate-token", headers={"Origin": "http://evil.example"}).status_code == 403
    with TestClient(app, client=("192.168.1.50", 1), headers={"X-Token": config.token}) as phone:
        assert phone.post("/local/rotate-token").status_code == 403


def test_rotate_token_persists_and_notifies(tmp_path):
    cfg = Config(tmp_path / "c.json")
    seen = []
    cfg.add_token_listener(seen.append)
    new = cfg.rotate_token()
    assert seen == [new] and Config(tmp_path / "c.json").token == new


def test_hostname_validation(tmp_path):
    path = tmp_path / "c.json"
    path.write_text('{"hostname": "Meu PC!!"}', encoding="utf-8")
    assert Config(path).hostname == "notebook"
    path.write_text('{"hostname": "Mesa-01"}', encoding="utf-8")
    assert Config(path).hostname == "mesa-01"


def test_device_registry():
    reg = DeviceRegistry()
    assert reg.touch("192.168.0.9", "x") is True and reg.touch("192.168.0.9", "x") is False
    assert reg.recent()[0]["label"] == "Dispositivo"
    assert device_label("127.0.0.1", "") == "Este notebook"
    reg.clear()
    assert reg.recent() == []
