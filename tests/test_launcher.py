"""Abrir/ativar aplicativos: maximizar, foco, apps lentos, já abertos e duplicidade (com Win32 simulado)."""
import logging

import pytest

from agent.errors import Unavailable
from agent.services import launcher as L
from agent.services import windows as w
from tests.fakewin import FakeWin32

OWN = 999


class Env:
    """Launcher com Win32, relógio e processos simulados. `sleep` avança o relógio e roda eventos agendados."""

    def __init__(self, monkeypatch):
        self.api = FakeWin32()
        self.wm = w.WindowManager(self.api, own_pid=OWN)
        self.now = 0.0
        self.events: list[tuple[float, callable]] = []   # (instante, ação): janelas que "aparecem" com o tempo
        self.shell_calls: list[str] = []
        self.shell_pid: int | None = 4242
        self.shell_error: Exception | None = None
        self.alive: set[int] = {4242}
        self.running: dict[str, set[int]] = {}           # nome do exe -> pids
        self.sleeps = 0
        self.l = L.Launcher(manager=self.wm, shell=self._shell)
        self.l._now, self.l._sleep, self.l._spawn = lambda: self.now, self._sleep, lambda fn: fn()  # thread síncrona
        monkeypatch.setattr(L.psutil, "pid_exists", lambda pid: pid in self.alive)
        monkeypatch.setattr(self.l, "_pids_named", lambda exe: self.running.get(exe, set()))
        monkeypatch.setattr(L.Launcher, "_descendants", staticmethod(lambda pid: set()))

    def _shell(self, target):
        self.shell_calls.append(target)
        if self.shell_error:
            raise self.shell_error
        return self.shell_pid

    def _sleep(self, delay):
        self.sleeps += 1
        self.now += delay
        for when, action in [e for e in self.events if e[0] <= self.now]:
            self.events.remove((when, action))
            action()

    def at(self, when, action):
        self.events.append((when, action))


@pytest.fixture
def env(monkeypatch):
    return Env(monkeypatch)


# ---------- abrir um app novo ----------
def test_new_app_is_maximized_and_focused_when_its_window_appears(env):
    env.api.add(50, pid=5, zoomed=True)
    env.api.fg = 50
    env.at(2.0, lambda: env.api.add(7, pid=4242, title="Bloco de Notas"))  # app lento: janela só aos 2 s
    assert env.l.open("notepad.exe") == "launched"
    assert env.shell_calls == ["notepad.exe"]
    assert env.api.w[7]["zoomed"] and env.api.fg == 7
    assert env.now < 5  # não esperou um tempo fixo: acabou assim que a janela surgiu


def test_waits_for_slow_app_up_to_timeout_then_gives_up_quietly(env, caplog):
    caplog.set_level(logging.INFO)
    env.l.open("lento.exe")  # a janela nunca aparece
    assert env.now >= L.WATCH_TIMEOUT and env.api.fg == 0
    assert "não apareceu" in caplog.text


def test_polling_backs_off_instead_of_busy_waiting(env):
    env.l.open("lento.exe")
    assert env.sleeps < L.WATCH_TIMEOUT / 0.1 / 2  # bem menos que 1 consulta a cada 100 ms


def test_window_of_the_launched_process_is_preferred_over_others(env):
    env.alive = {4242}
    env.api.add(60, pid=6000, title="Outra coisa")            # já existia
    env.at(0.3, lambda: env.api.add(8, pid=4242))             # a do app lançado
    env.at(0.3, lambda: env.api.add(9, pid=7000, title="Aviso qualquer"))  # intrusa surgindo ao mesmo tempo
    env.l.open("app.exe")
    assert env.api.fg == 8 and not env.api.w[9]["zoomed"]


def test_uwp_or_handoff_app_is_found_as_a_new_window(env):
    """Sem PID (UWP/protocolo) ou com processo que sai logo: a janela NOVA (não existente antes) é a do app."""
    env.shell_pid = None
    env.api.add(60, pid=6000, title="Já aberta")
    env.at(0.5, lambda: env.api.add(11, pid=ApplicationFrameHost))
    env.l.open("calc.exe")
    assert env.api.fg == 11 and env.api.w[11]["zoomed"] and not env.api.w[60]["zoomed"]


ApplicationFrameHost = 3000


def test_process_that_exits_and_hands_off_to_running_instance(env):
    env.alive = set()  # o processo lançado já terminou
    env.at(0.4, lambda: env.api.add(12, pid=1234))
    env.l.open("chrome.exe --x")
    assert env.api.fg == 12


def test_existing_app_that_raises_itself_is_detected_by_foreground_change(env):
    env.shell_pid = None
    env.api.add(60, pid=6000, title="Antes")
    env.api.add(61, pid=6100, title="App único")
    env.api.fg = 60
    env.at(0.3, lambda: setattr(env.api, "fg", 61))  # o próprio app se trouxe à frente
    env.l.open("ms-settings:")
    assert env.api.fg == 61 and env.api.w[61]["zoomed"]


def test_launch_does_not_block_the_request(env):
    """open() só inicia o processo e agenda o acompanhamento; a espera roda em outra thread."""
    scheduled = []
    env.l._spawn = scheduled.append
    env.l.open("lento.exe")
    assert len(scheduled) == 1 and env.sleeps == 0


def test_launch_failure_raises_unavailable_and_allows_retry(env):
    env.shell_error = Unavailable("Não foi possível abrir este app.")
    for _ in range(2):  # o segundo toque também tenta (a guarda não é gravada quando falha)
        with pytest.raises(Unavailable):
            env.l.open("x.exe")
    assert env.shell_calls == ["x.exe", "x.exe"]


# ---------- já está aberto ----------
def test_running_app_with_window_is_activated_not_relaunched(env):
    env.running["notepad.exe"] = {100}
    env.api.add(20, pid=100, title="Sem título - Bloco", iconic=True)
    env.api.add(50, pid=5)
    env.api.fg = 50
    assert env.l.open("notepad.exe") == "activated"
    assert env.shell_calls == []  # nenhuma instância nova
    assert not env.api.w[20]["iconic"] and env.api.w[20]["zoomed"] and env.api.fg == 20


def test_activation_goes_to_the_most_recent_window_of_the_app(env):
    env.running["app.exe"] = {100}
    env.api.add(21, pid=100, title="antiga")
    env.api.add(22, pid=100, title="recente")
    env.l.open("app.exe")
    assert env.api.fg == 22


def test_running_without_window_starts_the_target_normally(env):
    env.running["spotify.exe"] = {100}  # na bandeja, sem janela: iniciar o alvo faz o app mostrar a janela
    assert env.l.open("spotify.exe") == "launched" and env.shell_calls == ["spotify.exe"]


def test_focus_reports_whether_a_window_existed(env):
    assert env.l.focus("notepad.exe") is False
    env.running["notepad.exe"] = {100}
    assert env.l.focus("notepad.exe") is False   # processo sem janela
    env.api.add(20, pid=100)
    assert env.l.focus("notepad.exe") is True


def test_refused_foreground_still_counts_as_found_and_never_relaunches(env):
    env.running["app.exe"] = {100}
    env.api.add(20, pid=100)
    env.api.grants_focus = False
    assert env.l.open("app.exe") == "activated" and env.shell_calls == []


def test_explorer_always_opens_a_new_window(env):
    env.running["explorer.exe"] = {1}
    env.api.add(30, pid=1, title="Explorador")
    env.shell_pid = None
    env.at(0.3, lambda: env.api.add(31, pid=1, title="Este Computador"))
    assert env.l.open("explorer.exe") == "launched" and env.shell_calls == ["explorer.exe"]
    assert env.api.fg == 31 and not env.api.w[30]["zoomed"]


@pytest.mark.parametrize("target", ["https://www.google.com", "spotify:", "ms-settings:", "C:\\Pasta"])
def test_non_executable_targets_are_never_matched_to_running_processes(env, target):
    env.running["chrome.exe"] = {1}
    env.api.add(30, pid=1)
    assert env.l.focus(target) is False and env.l.is_running(target) is False


def test_shortcut_with_arguments_is_not_reused(env, monkeypatch):
    """Um atalho "chrome.exe --profile-directory=X" não é "o Chrome": abre o seu próprio, mesmo com Chrome aberto."""
    monkeypatch.setattr(L.Launcher, "_read_lnk", staticmethod(lambda p: ("C:\\x\\chrome.exe", "--profile=2")))
    env.running["chrome.exe"] = {1}
    env.api.add(30, pid=1)
    assert env.l.open("C:\\x\\Chrome Perfil.lnk") == "launched" and env.shell_calls == ["C:\\x\\Chrome Perfil.lnk"]


def test_shortcut_without_arguments_resolves_to_its_exe(env, monkeypatch):
    calls = []
    monkeypatch.setattr(L.Launcher, "_read_lnk", staticmethod(lambda p: calls.append(p) or ("C:\\x\\App.EXE", "")))
    env.running["app.exe"] = {1}
    env.api.add(30, pid=1)
    assert env.l.is_running("C:\\x\\App.lnk") and env.l.open("C:\\x\\App.lnk") == "activated"
    assert len(calls) == 1  # o atalho é lido uma vez (cache por data do arquivo)


# ---------- toques repetidos ----------
def test_double_tap_while_launching_does_not_start_a_second_instance(env):
    env.l._spawn = lambda fn: None  # o acompanhamento roda em outra thread: o relógio não avança entre os toques
    env.l.open("notepad.exe")
    env.l.open("notepad.exe")  # ainda dentro de START_GUARD e sem janela
    assert env.shell_calls == ["notepad.exe"]


def test_tap_after_guard_window_can_launch_again(env):
    env.l._spawn = lambda fn: None
    env.l.open("notepad.exe")
    env.now += L.START_GUARD + 1
    env.l.open("notepad.exe")
    assert len(env.shell_calls) == 2


def test_guard_is_per_target(env):
    env.l._spawn = lambda fn: None
    env.l.open("a.exe")
    env.l.open("b.exe")
    assert env.shell_calls == ["a.exe", "b.exe"]


# ---------- sem Windows ----------
def test_without_windows_nothing_is_opened_and_message_is_generic(monkeypatch):
    monkeypatch.setattr(L.sys, "platform", "linux")  # simula não-Windows mesmo quando o CI roda no Windows
    launcher = L.Launcher()
    with pytest.raises(Unavailable) as exc:
        launcher.open("calc.exe")
    assert "Windows" in str(exc.value) and "calc" not in str(exc.value)
    assert launcher.focus("calc.exe") is False and launcher.is_running("calc.exe") is False


def test_watch_errors_never_escape_the_background_thread(env, monkeypatch):
    def boom(*_a):
        raise RuntimeError("falha inesperada")
    monkeypatch.setattr(env.wm, "app_windows", boom)
    env.l._bring_up(1, set(), 0)  # só registra no log: a exceção não derruba a thread nem o agente
