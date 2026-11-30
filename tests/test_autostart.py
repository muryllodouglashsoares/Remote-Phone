import sys
import types

import pytest

from agent import autostart


class FakeKey:
    def __init__(self, store):
        self.store = store

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def make_fake_winreg(store: dict):
    m = types.SimpleNamespace(HKEY_CURRENT_USER=1, KEY_READ=1, KEY_SET_VALUE=2, REG_SZ=1)

    def open_key(root, path, res, access):
        if path not in store:
            raise FileNotFoundError
        return FakeKey(store[path])

    def create_key(root, path, res, access):
        return FakeKey(store.setdefault(path, {}))

    def query(key, name):
        if name not in key.store:
            raise FileNotFoundError
        return key.store[name], 1

    m.OpenKey, m.CreateKeyEx, m.QueryValueEx = open_key, create_key, query
    m.SetValueEx = lambda key, name, r, t, v: key.store.__setitem__(name, v)
    m.DeleteValue = lambda key, name: key.store.pop(name) if name in key.store else (_ for _ in ()).throw(
        FileNotFoundError())
    return m


@pytest.fixture
def reg(monkeypatch):
    store = {}
    monkeypatch.setattr(autostart, "_reg", lambda: make_fake_winreg(store))
    return store


def test_enable_disable_roundtrip(reg):
    assert autostart.is_enabled() is False
    autostart.enable()
    assert autostart.is_enabled() is True
    assert reg[autostart.RUN_KEY][autostart.VALUE_NAME] == autostart.launch_command()
    autostart.disable()
    assert autostart.is_enabled() is False


def test_disable_when_never_enabled_is_noop(reg):
    autostart.disable()
    autostart.enable()
    autostart.disable()
    autostart.disable()


def test_command_has_no_console_and_background_flag(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\PhoneRemote.exe")
    assert autostart.launch_command() == '"C:\\Apps\\PhoneRemote.exe" --background'
    monkeypatch.setattr(sys, "frozen", False)
    cmd = autostart.launch_command()
    assert "pythonw" in cmd and "phone_remote.pyw" in cmd and cmd.endswith("--background")


def test_is_enabled_ignores_path_case(reg, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Program Files\Phone Remote\PhoneRemote.exe")
    reg.setdefault(autostart.RUN_KEY, {})[autostart.VALUE_NAME] = (
        '"c:\\program files\\phone remote\\phoneremote.exe" --background'.replace("\\\\", "\\"))
    assert autostart.is_enabled() is True
