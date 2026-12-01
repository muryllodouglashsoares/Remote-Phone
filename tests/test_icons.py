"""Ícones: cache em disco, invalidação, falhas, concorrência, recorte e glifos genéricos de reserva."""
import io
import os
import threading
import time

import pytest
from PIL import Image

from agent.services import icons
from agent.services import launcher as L

PNG = b"\x89PNG\r\n\x1a\nreal"


class Extractor:
    def __init__(self, data=PNG, delay=0.0):
        self.calls, self.data, self.delay = [], data, delay

    def __call__(self, path):
        self.calls.append(path)
        time.sleep(self.delay)
        return self.data


@pytest.fixture
def exe(tmp_path):
    f = tmp_path / "app" / "App.exe"
    f.parent.mkdir()
    f.write_bytes(b"MZ")
    return str(f)


def make(tmp_path, extractor):
    launcher = L.Launcher(cache_dir=tmp_path / "data")
    launcher._extract = extractor
    return launcher


def test_icon_is_extracted_once_then_served_from_disk_cache(tmp_path, exe):
    ex = Extractor()
    launcher = make(tmp_path, ex)
    assert launcher.icon_png(exe) == PNG and launcher.icon_png(exe) == PNG
    assert len(ex.calls) == 1
    again = make(tmp_path, Extractor())  # reinício do agente: continua usando o cache
    assert again.icon_png(exe) == PNG and again._extract.calls == []


def test_cache_lives_in_versioned_dir_so_old_32px_icons_are_not_reused(tmp_path, exe):
    old = tmp_path / "data" / "icons"
    old.mkdir(parents=True)
    (old / f"{L.catalog_key(exe)}.png").write_bytes(b"velho-32px")
    ex = Extractor()
    assert make(tmp_path, ex).icon_png(exe) == PNG and len(ex.calls) == 1
    assert (tmp_path / "data" / L.ICON_DIR / f"{L.catalog_key(exe)}.png").is_file()


def test_cache_is_refreshed_when_the_app_file_changes(tmp_path, exe):
    ex = Extractor()
    launcher = make(tmp_path, ex)
    launcher.icon_png(exe)
    future = time.time() + 100
    os.utime(exe, (future, future))  # app atualizado depois de o ícone ter sido guardado
    ex.data = PNG + b"novo"
    assert launcher.icon_png(exe) == PNG + b"novo" and len(ex.calls) == 2


def test_failure_is_remembered_but_retried_later(tmp_path, exe):
    ex = Extractor(data=None)
    launcher = make(tmp_path, ex)
    now = [1000.0]
    launcher._now = lambda: now[0]
    assert launcher.icon_png(exe) is None and launcher.icon_png(exe) is None
    assert len(ex.calls) == 1            # não insiste a cada requisição
    now[0] += L.NO_ICON_RETRY + 1
    ex.data = PNG
    assert launcher.icon_png(exe) == PNG and len(ex.calls) == 2   # e tenta de novo depois


def test_extractor_exception_is_contained(tmp_path, exe):
    def boom(_p):
        raise OSError("GDI falhou")
    assert make(tmp_path, boom).icon_png(exe) is None


def test_concurrent_requests_extract_only_once(tmp_path, exe):
    ex = Extractor(delay=0.05)
    launcher = make(tmp_path, ex)
    out = []
    threads = [threading.Thread(target=lambda: out.append(launcher.icon_png(exe))) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert out == [PNG] * 8 and len(ex.calls) == 1


def test_targets_without_a_file_are_not_extracted(tmp_path):
    ex = Extractor()
    launcher = make(tmp_path, ex)
    for target in ("spotify:", "ms-settings:", "https://www.google.com"):
        assert launcher.icon_png(target) is None
    assert ex.calls == []  # URL e protocolos: sem arquivo; o painel usa o glifo genérico


def test_no_extractor_off_windows_returns_none(tmp_path, exe, monkeypatch):
    monkeypatch.setattr(L.sys, "platform", "linux")  # simula não-Windows mesmo quando o CI roda no Windows
    assert L.Launcher(cache_dir=tmp_path).icon_png(exe) is None


def test_warm_icons_fills_cache_in_background(tmp_path, exe):
    ex = Extractor()
    launcher = make(tmp_path, ex)
    launcher.warm_icons([exe, "spotify:"])
    for _ in range(100):
        if ex.calls:
            break
        time.sleep(0.02)
    assert ex.calls == [exe]
    time.sleep(0.05)
    assert launcher.icon_png(exe) == PNG and len(ex.calls) == 1


def test_cache_write_is_atomic_no_tmp_left(tmp_path, exe):
    make(tmp_path, Extractor()).icon_png(exe)
    assert not list((tmp_path / "data").rglob("*.tmp"))


# ---------- recorte/redimensionamento (Pillow, roda em qualquer sistema) ----------
def _img(size, box):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    img.paste((200, 30, 30, 255), box)
    return img


def test_fit_crops_transparent_margin_of_a_jumbo_icon_and_limits_size():
    out = icons._fit(_img(256, (16, 16, 240, 240)))   # ícone de 224 px dentro de uma tela de 256
    assert out.size == (icons.MAX_SIDE, icons.MAX_SIDE)


def test_fit_does_not_blow_up_small_legacy_icons():
    out = icons._fit(_img(256, (112, 112, 144, 144)))  # só 32 px úteis no meio da tela de 256
    assert out.size == (int(32 * icons.MAX_UPSCALE),) * 2


def test_fit_centers_non_square_icons_on_a_square_canvas():
    out = icons._fit(_img(256, (0, 100, 200, 140)))   # 200 x 40
    assert out.width == out.height and out.getpixel((out.width // 2, out.height // 2))[3] == 255
    assert out.getpixel((0, 0))[3] == 0


def test_fit_rejects_fully_transparent_icon():
    assert icons._fit(Image.new("RGBA", (64, 64), (0, 0, 0, 0))) is None


def test_icon_png_is_none_off_windows():
    assert icons.icon_png("C:\\x.exe") is None


def test_fit_result_is_a_small_png():
    out = io.BytesIO()
    icons._fit(_img(256, (10, 10, 250, 250))).save(out, "PNG", optimize=True)
    assert out.getvalue().startswith(b"\x89PNG") and len(out.getvalue()) < 4000


# ---------- glifo genérico de reserva ----------
@pytest.mark.parametrize("target,kind", [
    ("https://www.google.com", "globe"), ("http://x.local", "globe"),
    ("spotify:", "music"), ("ms-settings:", "settings"), ("mailto:a@b.c", "mail"), ("zoommtg:", "app-window"),
    ("explorer.exe", "folder"), ("calc.exe", "calculator"), ("C:\\Windows\\System32\\notepad.exe", "file-text"),
    ("taskmgr.exe", "activity"), ("powershell.exe", "terminal"), ("control.exe", "settings"),
    ("C:\\Program Files\\Foo\\Foo.exe", "app-window"), ("C:\\Users\\x\\Code.lnk", "app-window"),
    ("", "app-window"),
])
def test_app_kind(target, kind):
    assert L.app_kind(target) == kind


def test_app_kind_detects_real_folders(tmp_path):
    assert L.app_kind(str(tmp_path)) == "folder"


def test_app_kind_never_returns_anything_but_known_glyphs():
    known = {"globe", "music", "settings", "mail", "app-window", "folder", "calculator", "file-text",
             "activity", "terminal"}
    for t in ("a:b", "C:\\a\\b", "x", "x.exe", "ftp://a", "\\\\srv\\share"):
        assert L.app_kind(t) in known
