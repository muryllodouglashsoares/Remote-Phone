"""Regras de janelas (maximizar, foco, escolha da janela do app) testadas com um Win32 simulado."""
import pytest

from agent.services import windows as w
from tests.fakewin import FakeWin32

OWN = 999


@pytest.fixture
def api():
    return FakeWin32()


@pytest.fixture
def wm(api):
    return w.WindowManager(api, own_pid=OWN)


# ---------- o que conta como "janela de aplicativo" ----------
@pytest.mark.parametrize("override", [
    {"visible": False}, {"owner": 5}, {"ex": w.WS_EX_TOOLWINDOW}, {"ex": w.WS_EX_NOACTIVATE},
    {"style": 0x80000000}, {"title": ""}, {"cloaked": True}, {"cls": "Shell_TrayWnd"}, {"cls": "Progman"},
    {"pid": OWN},
], ids=["invisivel", "com-dono", "toolwindow", "noactivate", "sem-moldura(splash)", "sem-titulo", "cloaked",
        "barra-de-tarefas", "area-de-trabalho", "janela-do-proprio-agente"])
def test_non_app_windows_are_ignored(api, wm, override):
    api.add(1, **({"pid": 10} | override))
    assert wm.app_windows() == []


def test_toolwindow_with_appwindow_flag_counts(api, wm):
    api.add(1, pid=10, ex=w.WS_EX_TOOLWINDOW | w.WS_EX_APPWINDOW)
    assert wm.app_windows() == [1]


def test_windows_of_filters_by_pid_and_keeps_z_order(api, wm):
    api.add(1, pid=10)
    api.add(2, pid=20)
    api.add(3, pid=10)  # mais recente (topo da pilha)
    assert wm.windows_of({10}) == [3, 1] and wm.windows_of({20}) == [2] and wm.windows_of({30}) == []


# ---------- maximizar e ativar ----------
def test_activate_maximizes_and_takes_foreground(api, wm):
    api.add(1, pid=10)
    api.fg = 50
    api.add(50, pid=5)
    assert wm.activate(1) is True
    assert ("show", 1, w.SW_MAXIMIZE) in api.calls and api.w[1]["zoomed"] and api.fg == 1


def test_activate_restores_minimized_window_first(api, wm):
    api.add(1, pid=10, iconic=True)
    wm.activate(1)
    shows = [c for c in api.calls if c[0] == "show"]
    assert shows[0] == ("show", 1, w.SW_RESTORE) and not api.w[1]["iconic"]


def test_fixed_size_windows_are_not_forced_to_maximize(api, wm):
    api.add(1, pid=10, style=w.WS_CAPTION)  # sem WS_MAXIMIZEBOX (ex.: diálogos, calculadora clássica)
    wm.activate(1)
    assert not api.w[1]["zoomed"] and not [c for c in api.calls if c == ("show", 1, w.SW_MAXIMIZE)]
    assert api.fg == 1


def test_already_maximized_window_is_not_maximized_again(api, wm):
    api.add(1, pid=10, zoomed=True)
    wm.activate(1)
    assert [c for c in api.calls if c[0] == "show"] == []


def test_window_already_in_foreground_is_a_noop_for_focus(api, wm):
    api.add(1, pid=10, zoomed=True)
    api.fg = 1
    assert wm.activate(1) is True
    assert not [c for c in api.calls if c[0] in ("attach", "foreground")]


def test_foreground_uses_and_releases_input_attachment(api, wm):
    api.needs_attach = True
    api.add(50, pid=5)
    api.add(1, pid=10)
    api.fg = 50
    assert wm.activate(1) is True
    kinds = [c for c in api.calls if c[0] in ("attach", "foreground")]
    assert kinds == [("attach", True), ("foreground", 1), ("attach", False)]  # liga, foca e SEMPRE desliga


def test_attachment_is_released_even_if_focus_call_fails(api, wm, monkeypatch):
    api.add(50, pid=5)
    api.add(1, pid=10)
    api.fg = 50

    def boom(_h):
        raise OSError("falha")
    monkeypatch.setattr(api, "set_foreground", boom)
    with pytest.raises(OSError):
        wm.activate(1)
    assert ("attach", False) in api.calls


def test_when_windows_refuses_focus_window_still_goes_on_top(api, wm):
    api.grants_focus = False
    api.add(50, pid=5)
    api.add(1, pid=10)
    api.fg = 50
    assert wm.activate(1) is False  # não finge sucesso
    assert api.order[0] == 1 and ("topmost", 1, True) in api.calls and ("topmost", 1, False) in api.calls
    assert ("switch", 1) in api.calls


def test_no_foreground_window_at_all_does_not_attach(api, wm):
    api.add(1, pid=10)
    api.fg = 0  # ex.: tela bloqueada
    wm.activate(1)
    assert ("attach", True) not in api.calls and api.fg == 1


def test_win32api_only_instantiates_on_windows():
    import sys
    if sys.platform != "win32":
        with pytest.raises(OSError):
            w.Win32Api()
        assert w.default_manager() is None
        with pytest.raises(OSError):
            w.shell_start("calc.exe")
