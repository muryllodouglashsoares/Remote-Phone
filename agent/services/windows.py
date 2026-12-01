"""Janelas do Windows: iniciar um alvo e deixar a janela dele maximizada, ativa e em primeiro plano.

Três camadas, para que a lógica seja testável sem Windows:
- `Win32Api`: camada fina (ctypes) sobre user32/dwmapi/kernel32. É a única que toca o sistema de verdade.
- `WindowManager`: regras (o que é "janela de aplicativo", maximizar só quando possível, política de foco).
- `shell_start`: ShellExecuteEx, que devolve o PID do processo criado quando o Windows informa um.

Limites do Windows (documentados em docs/DECISOES-ARQUITETURAIS.md):
- O Windows só deixa um processo roubar o foco em certas condições. Usamos AttachThreadInput para herdar o
  direito de foco da janela atual; se ainda assim for recusado, a janela é levada ao topo da pilha (alternando
  TOPMOST) mesmo sem foco. Nunca alteramos configurações globais do usuário.
- Janelas de apps elevados (administrador) não podem ser controladas por um processo comum (UIPI).
- Com a tela bloqueada ou um prompt do UAC aberto, nada é ativado.
"""
import ctypes
import logging
import os
import sys
from ctypes import wintypes

log = logging.getLogger("phone_remote.windows")

# --- constantes do Win32 ---
GWL_STYLE, GWL_EXSTYLE, GW_OWNER = -16, -20, 4
WS_CAPTION, WS_THICKFRAME, WS_MAXIMIZEBOX = 0x00C00000, 0x00040000, 0x00010000
WS_EX_TOOLWINDOW, WS_EX_APPWINDOW, WS_EX_NOACTIVATE = 0x00000080, 0x00040000, 0x08000000
SW_SHOWMAXIMIZED, SW_MAXIMIZE, SW_RESTORE = 3, 3, 9
HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
SWP_NOSIZE, SWP_NOMOVE, SWP_SHOWWINDOW = 0x1, 0x2, 0x40
DWMWA_CLOAKED = 14
SEE_MASK_NOCLOSEPROCESS, SEE_MASK_NOASYNC, SEE_MASK_FLAG_NO_UI = 0x40, 0x100, 0x400
COINIT_APARTMENTTHREADED, COINIT_DISABLE_OLE1DDE = 0x2, 0x4

# Janelas do próprio shell/UWP que nunca são "a janela do aplicativo".
_SKIP_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow",
                 "TopLevelWindowForOverflowXamlIsland", "Windows.UI.Core.CoreWindow",
                 "XamlExplorerHostIslandWindow"}


class WindowManager:
    """Regras sobre janelas, independentes de ctypes (recebe um `api` com a interface de Win32Api)."""

    def __init__(self, api, own_pid: int | None = None):
        self.api = api
        self.own_pid = os.getpid() if own_pid is None else own_pid

    # ---------- consulta ----------
    def is_app_window(self, hwnd: int) -> bool:
        """Janela principal de um app: visível, sem dono, com moldura e título, e não oculta (cloaked)."""
        a = self.api
        if not a.is_visible(hwnd) or a.owner(hwnd):
            return False
        ex = a.ex_style(hwnd)
        if (ex & WS_EX_TOOLWINDOW and not ex & WS_EX_APPWINDOW) or ex & WS_EX_NOACTIVATE:
            return False
        style = a.style(hwnd)
        if (style & WS_CAPTION) != WS_CAPTION and not style & WS_THICKFRAME:
            return False  # splash screens e popups sem moldura
        if not a.title_len(hwnd) or a.cloaked(hwnd) or a.class_name(hwnd) in _SKIP_CLASSES:
            return False
        return a.pid(hwnd) != self.own_pid

    def app_windows(self) -> list[int]:
        """Janelas de aplicativos, da mais acima para a mais abaixo na pilha (a mais recente primeiro)."""
        return [h for h in self.api.enum_windows() if self.is_app_window(h)]

    def windows_of(self, pids: set[int]) -> list[int]:
        return [h for h in self.app_windows() if self.api.pid(h) in pids]

    def pid_of(self, hwnd: int) -> int:
        return self.api.pid(hwnd)

    def foreground(self) -> int:
        return self.api.foreground()

    # ---------- ação ----------
    def activate(self, hwnd: int, maximize: bool = True) -> bool:
        """Restaura se minimizada, maximiza (só se a janela tiver o botão de maximizar) e traz para a frente.
        Devolve True se a janela ficou com o foco; False se o Windows recusou o foco (a janela ainda sobe)."""
        a = self.api
        if a.is_iconic(hwnd):
            a.show(hwnd, SW_RESTORE)
        if maximize and a.style(hwnd) & WS_MAXIMIZEBOX and not a.is_zoomed(hwnd):
            a.show(hwnd, SW_MAXIMIZE)  # calculadora e diálogos de tamanho fixo ficam como estão
        return self._to_foreground(hwnd)

    def _to_foreground(self, hwnd: int) -> bool:
        a = self.api
        current = a.foreground()
        if current == hwnd:
            return True
        me = a.current_thread()
        other = a.thread(current) if current else 0
        attached = bool(other and other != me and a.attach(me, other, True))
        try:  # compartilhar a fila de entrada com a janela ativa dá ao agente o direito de trocar o foco
            a.bring_to_top(hwnd)
            a.set_foreground(hwnd)
        finally:
            if attached:
                a.attach(me, other, False)
        if a.foreground() == hwnd:
            return True
        a.set_topmost(hwnd, True)   # sem foco, ao menos fica visível acima das outras janelas
        a.set_topmost(hwnd, False)
        a.switch_to(hwnd)
        return a.foreground() == hwnd


class Win32Api:
    """ctypes sobre user32/dwmapi/kernel32. Só instanciar no Windows."""

    def __init__(self):
        if sys.platform != "win32":
            raise OSError("Win32Api só existe no Windows.")
        dll = ctypes.windll
        self.user32, self.kernel32, self.dwm = dll.user32, dll.kernel32, dll.dwmapi
        u, k = self.user32, self.kernel32
        self._enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        u.EnumWindows.argtypes = [self._enum_proc, wintypes.LPARAM]
        for name in ("IsWindowVisible", "IsIconic", "IsZoomed", "BringWindowToTop", "SetForegroundWindow",
                     "GetWindowTextLengthW"):
            getattr(u, name).argtypes = [wintypes.HWND]
        u.IsWindowVisible.restype = u.IsIconic.restype = u.IsZoomed.restype = wintypes.BOOL
        u.BringWindowToTop.restype = u.SetForegroundWindow.restype = wintypes.BOOL
        u.GetWindowTextLengthW.restype = ctypes.c_int
        u.GetWindow.argtypes, u.GetWindow.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
        self._long = getattr(u, "GetWindowLongPtrW", None) or u.GetWindowLongW
        self._long.argtypes, self._long.restype = [wintypes.HWND, ctypes.c_int], ctypes.c_ssize_t
        u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u.GetWindowThreadProcessId.restype = wintypes.DWORD
        u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetClassNameW.restype = ctypes.c_int
        u.ShowWindow.argtypes, u.ShowWindow.restype = [wintypes.HWND, ctypes.c_int], wintypes.BOOL
        u.GetForegroundWindow.argtypes, u.GetForegroundWindow.restype = [], wintypes.HWND
        u.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
        u.AttachThreadInput.restype = wintypes.BOOL
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, wintypes.UINT]
        u.SetWindowPos.restype = wintypes.BOOL
        u.SwitchToThisWindow.argtypes, u.SwitchToThisWindow.restype = [wintypes.HWND, wintypes.BOOL], None
        k.GetCurrentThreadId.argtypes, k.GetCurrentThreadId.restype = [], wintypes.DWORD
        self.dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p,
                                                   wintypes.DWORD]
        self.dwm.DwmGetWindowAttribute.restype = ctypes.c_long

    def enum_windows(self) -> list[int]:
        found: list[int] = []

        def callback(hwnd, _lparam):
            found.append(hwnd)
            return True
        self.user32.EnumWindows(self._enum_proc(callback), 0)
        return found

    def is_visible(self, hwnd): return bool(self.user32.IsWindowVisible(hwnd))
    def is_iconic(self, hwnd): return bool(self.user32.IsIconic(hwnd))
    def is_zoomed(self, hwnd): return bool(self.user32.IsZoomed(hwnd))
    def owner(self, hwnd): return self.user32.GetWindow(hwnd, GW_OWNER) or 0
    def style(self, hwnd): return self._long(hwnd, GWL_STYLE) & 0xFFFFFFFF
    def ex_style(self, hwnd): return self._long(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF
    def title_len(self, hwnd): return self.user32.GetWindowTextLengthW(hwnd)

    def class_name(self, hwnd) -> str:
        buf = ctypes.create_unicode_buffer(256)
        self.user32.GetClassNameW(hwnd, buf, 256)
        return buf.value

    def pid(self, hwnd) -> int:
        pid = wintypes.DWORD()
        self.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value

    def thread(self, hwnd) -> int:
        return self.user32.GetWindowThreadProcessId(hwnd, None)

    def cloaked(self, hwnd) -> bool:
        value = wintypes.DWORD()
        hr = self.dwm.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(value), ctypes.sizeof(value))
        return hr == 0 and value.value != 0

    def show(self, hwnd, cmd): self.user32.ShowWindow(hwnd, cmd)
    def foreground(self) -> int: return self.user32.GetForegroundWindow() or 0
    def current_thread(self) -> int: return self.kernel32.GetCurrentThreadId()
    def attach(self, a, b, on) -> bool: return bool(self.user32.AttachThreadInput(a, b, on))
    def bring_to_top(self, hwnd): self.user32.BringWindowToTop(hwnd)
    def set_foreground(self, hwnd) -> bool: return bool(self.user32.SetForegroundWindow(hwnd))
    def switch_to(self, hwnd): self.user32.SwitchToThisWindow(hwnd, True)

    def set_topmost(self, hwnd, on: bool):
        self.user32.SetWindowPos(hwnd, HWND_TOPMOST if on else HWND_NOTOPMOST, 0, 0, 0, 0,
                                 SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)


def default_manager() -> WindowManager | None:
    """Gerenciador real no Windows; None nos demais sistemas (ou se a camada ctypes falhar)."""
    if sys.platform != "win32":
        return None
    try:
        return WindowManager(Win32Api())
    except Exception as exc:  # pragma: no cover - depende do Windows
        log.warning("Gerenciamento de janelas indisponível: %s", exc)
        return None


class SHELLEXECUTEINFOW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
                ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
                ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
                ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]


def shell_start(target: str) -> int | None:
    """Abre `target` como o Explorer faria (exe, .lnk, pasta, URL, protocolo), pedindo janela maximizada.
    Devolve o PID do processo criado, ou None quando o Windows não informa um (UWP, protocolos, apps que
    repassam a abertura a uma instância existente). Levanta OSError se o Windows recusar o alvo."""
    if sys.platform != "win32":
        raise OSError("Só é possível abrir aplicativos no Windows.")
    shell32, kernel32, ole32 = ctypes.windll.shell32, ctypes.windll.kernel32, ctypes.windll.ole32
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
    shell32.ShellExecuteExW.restype = wintypes.BOOL
    kernel32.GetProcessId.argtypes, kernel32.GetProcessId.restype = [wintypes.HANDLE], wintypes.DWORD
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    info = SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC | SEE_MASK_FLAG_NO_UI
    info.lpVerb, info.lpFile, info.nShow = "open", target, SW_SHOWMAXIMIZED
    inited = ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE) in (0, 1)
    try:
        if not shell32.ShellExecuteExW(ctypes.byref(info)):
            raise ctypes.WinError()
        pid = None
        if info.hProcess:
            pid = kernel32.GetProcessId(info.hProcess) or None
            kernel32.CloseHandle(info.hProcess)
        return pid
    finally:
        if inited:
            ole32.CoUninitialize()
