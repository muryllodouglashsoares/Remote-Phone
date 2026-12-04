"""Substitutos dos serviços do Windows para testar sem hardware."""
from agent.errors import Unavailable


class FakeAudio:
    def __init__(self, level=40, muted=False, available=True):
        self.level, self.muted, self.available = level, muted, available

    def _check(self):
        if not self.available:
            raise Unavailable("Nenhum dispositivo de áudio disponível.")

    def get(self):
        self._check()
        return {"level": self.level, "muted": self.muted}

    def set_level(self, level):
        self._check()
        self.level = max(0, min(100, level))
        if self.level > 0:
            self.muted = False

    def set_muted(self, muted):
        self._check()
        self.muted = (not self.muted) if muted is None else muted


class FakeDisplay:
    def __init__(self, level=60):
        self.level = level

    def get(self):
        return self.level

    def set(self, level):
        if self.level is None:
            raise Unavailable("Este monitor não permite controle de brilho.")
        self.level = max(0, min(100, level))
        return self.level


class FakeMedia:
    def __init__(self):
        self.pressed = []

    def press(self, action):
        self.pressed.append(action)

    async def now_playing(self):
        return getattr(self, "playing", {"supported": True, "available": False})

    async def seek(self, position_ms):
        error = getattr(self, "seek_error", None)
        if error:
            raise error
        self.seeked = [*getattr(self, "seeked", []), position_ms]
        return position_ms

    def cover(self):
        return getattr(self, "cover_data", None)  # (bytes, mime) ou None


PNG = b"\x89PNG\r\n\x1a\nfake"


class FakeLauncher:
    CATALOG = [
        {"key": "k-notepad", "name": "Bloco de Notas", "target": "C:\\Windows\\notepad.exe"},
        {"key": "k-calc", "name": "Calculadora", "target": "calc.exe"},
        {"key": "k-code", "name": "Visual Studio Code", "target": "C:\\Users\\x\\Code.lnk"},
    ]

    def __init__(self, fail=False):
        self.opened, self.fail = [], fail
        self.windows: set[str] = set()   # alvos que estão abertos COM janela (focus os encontra)
        self.focused: list[str] = []
        self.fail_targets: set[str] = set()

    def focus(self, target):
        if target in self.windows:
            self.focused.append(target)
            return True
        return False

    def catalog(self):
        return [dict(c) for c in self.CATALOG]

    def icon_png(self, target, name=None):
        return PNG if target in ("explorer.exe", "C:\\Windows\\notepad.exe") else None

    def open(self, target):
        if self.fail or target in self.fail_targets:
            raise Unavailable("Não foi possível abrir este app.")
        if target in self.windows:
            self.focused.append(target)
            return "activated"
        self.opened.append(target)
        return "launched"


class FakeSystem:
    def __init__(self):
        self.calls = []
        self.fail = False

    def _do(self, name):
        if self.fail:
            raise Unavailable("Não foi possível executar.")
        self.calls.append(name)

    def battery(self):
        return {"percent": 80, "charging": True}

    def lock(self):
        self._do("lock")

    def sleep(self):
        self._do("sleep")

    def screenshot(self):
        self._do("screenshot")
        return PNG

    def power(self, action, delay=10):
        self._do(action)
        return delay

    def cancel_power(self):
        self._do("cancel")
        return True


class FakeSlides:
    def __init__(self):
        self.pressed = []

    def press(self, direction):
        self.pressed.append(direction)
