"""Win32 simulado (mesma interface de agent.services.windows.Win32Api) para testar janelas sem Windows."""
from agent.services.windows import WS_CAPTION, WS_MAXIMIZEBOX, WS_THICKFRAME

FRAMED = WS_CAPTION | WS_THICKFRAME | WS_MAXIMIZEBOX


class FakeWin32:
    def __init__(self):
        self.w: dict[int, dict] = {}
        self.order: list[int] = []        # pilha de janelas, da mais acima para a mais abaixo
        self.fg = 0
        self.calls: list[tuple] = []
        self.grants_focus = True           # False simula a política de foreground do Windows
        self.needs_attach = False          # True: só concede o foco se as filas de entrada estiverem ligadas
        self._attached = False
        self.thread_id = 1

    def add(self, hwnd, pid, title="App", style=FRAMED, **kw):
        self.w[hwnd] = dict(visible=True, owner=0, ex=0, style=style, title=title, cls="Cls", pid=pid, thread=100 + pid,
                            cloaked=False, iconic=False, zoomed=False) | kw
        self.order.insert(0, hwnd)
        return hwnd

    # --- interface de Win32Api ---
    def enum_windows(self): return list(self.order)
    def is_visible(self, h): return self.w[h]["visible"]
    def is_iconic(self, h): return self.w[h]["iconic"]
    def is_zoomed(self, h): return self.w[h]["zoomed"]
    def owner(self, h): return self.w[h]["owner"]
    def style(self, h): return self.w[h]["style"]
    def ex_style(self, h): return self.w[h]["ex"]
    def title_len(self, h): return len(self.w[h]["title"])
    def class_name(self, h): return self.w[h]["cls"]
    def pid(self, h): return self.w[h]["pid"]
    def thread(self, h): return self.w[h]["thread"]
    def cloaked(self, h): return self.w[h]["cloaked"]
    def foreground(self): return self.fg
    def current_thread(self): return self.thread_id

    def show(self, h, cmd):
        self.calls.append(("show", h, cmd))
        if cmd == 9:      # SW_RESTORE
            self.w[h]["iconic"] = False
        elif cmd == 3:    # SW_MAXIMIZE
            self.w[h]["zoomed"], self.w[h]["iconic"] = True, False

    def attach(self, a, b, on):
        self.calls.append(("attach", on))
        self._attached = on
        return True

    def bring_to_top(self, h):
        self.calls.append(("top", h))
        self.order.remove(h)
        self.order.insert(0, h)

    def set_foreground(self, h):
        self.calls.append(("foreground", h))
        if self.grants_focus and (self._attached or not self.needs_attach):
            self.fg = h
            return True
        return False

    def set_topmost(self, h, on): self.calls.append(("topmost", h, on))
    def switch_to(self, h): self.calls.append(("switch", h))
