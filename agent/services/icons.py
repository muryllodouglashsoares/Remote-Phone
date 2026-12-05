"""Extração do ícone de um executável/atalho do Windows como PNG (Shell API + GDI via ctypes).

Primeiro tenta a lista de imagens "jumbo" do shell (até 256 px, nítida em telas de celular); se não houver,
usa o ícone grande de 32 px. O resultado é recortado ao conteúdo e limitado a MAX_SIDE px para ficar leve.
"""
import ctypes
import io
import sys
from ctypes import wintypes

SHGFI_ICON, SHGFI_LARGEICON, SHGFI_SYSICONINDEX, SHGFI_PIDL = 0x100, 0x0, 0x4000, 0x8
SHELL_PREFIX = "shell:"  # item do shell (shell:AppsFolder\\<AUMID>, apps da Microsoft Store), não um arquivo
SHIL_JUMBO, ILD_TRANSPARENT = 4, 0x1
DIB_RGB_COLORS, BI_RGB = 0, 0
MAX_SIDE = 128         # px do PNG final (o painel mostra ~40 px CSS; 128 cobre telas 3x)
MAX_UPSCALE = 2.0      # ícones antigos de 32 px sobem no máximo 2x (64 px): mais que isso só borra


class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16),
                ("Data4", ctypes.c_ubyte * 8)]


IID_IImageList = GUID(0x46EB5926, 0x582E, 0x4017,
                      (ctypes.c_ubyte * 8)(0x9F, 0xDF, 0xE8, 0x99, 0x8D, 0xAA, 0x09, 0x50))


class SHFILEINFOW(ctypes.Structure):
    _fields_ = [("hIcon", wintypes.HANDLE), ("iIcon", ctypes.c_int), ("dwAttributes", wintypes.DWORD),
                ("szDisplayName", wintypes.WCHAR * 260), ("szTypeName", wintypes.WCHAR * 80)]


class ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", wintypes.BOOL), ("xHotspot", wintypes.DWORD), ("yHotspot", wintypes.DWORD),
                ("hbmMask", wintypes.HANDLE), ("hbmColor", wintypes.HANDLE)]


class BITMAP(ctypes.Structure):
    _fields_ = [("bmType", wintypes.LONG), ("bmWidth", wintypes.LONG), ("bmHeight", wintypes.LONG),
                ("bmWidthBytes", wintypes.LONG), ("bmPlanes", wintypes.WORD), ("bmBitsPixel", wintypes.WORD),
                ("bmBits", wintypes.LPVOID)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]


def _bitmap_bgra(gdi32, user32, hbitmap, width: int, height: int) -> bytes:
    header = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), width, -height, 1, 32, BI_RGB, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(width * height * 4)
    hdc = user32.GetDC(None)
    try:
        gdi32.GetDIBits(hdc, hbitmap, 0, height, buf, ctypes.byref(header), DIB_RGB_COLORS)
    finally:
        user32.ReleaseDC(None, hdc)
    return buf.raw


def fit_logo(img):
    """Recorta a margem transparente e ajusta a MAX_SIDE (ampliando no máx. MAX_UPSCALE), em tela quadrada.
    Proporção preservada; a logo fica centralizada. Serve para ícones extraídos e para logos locais."""
    from PIL import Image

    box = img.getchannel("A").getbbox()
    if box is None:
        return None  # ícone totalmente transparente: inútil
    img = img.crop(box)
    w, h = img.size
    scale = min(MAX_SIDE / max(w, h), MAX_UPSCALE)
    if scale != 1:
        img = img.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
    side = max(img.size)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
    return canvas


class _Win:
    """DLLs do Windows com assinaturas declaradas (ponteiros de 64 bits não podem usar o padrão int)."""

    def __init__(self):
        dll = ctypes.windll
        self.shell32, self.user32, self.gdi32 = dll.shell32, dll.user32, dll.gdi32
        self.ole32, self.comctl32 = dll.ole32, dll.comctl32
        self.shell32.SHGetFileInfoW.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(SHFILEINFOW),
                                                wintypes.UINT, wintypes.UINT]
        self.shell32.SHGetFileInfoW.restype = ctypes.c_size_t
        self.shell32.SHParseDisplayName.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p,
                                                    ctypes.POINTER(ctypes.c_void_p), wintypes.ULONG,
                                                    ctypes.POINTER(wintypes.ULONG)]
        self.shell32.SHParseDisplayName.restype = ctypes.c_long
        self.ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        self.shell32.SHGetImageList.argtypes = [ctypes.c_int, ctypes.POINTER(GUID),
                                                ctypes.POINTER(ctypes.c_void_p)]
        self.shell32.SHGetImageList.restype = ctypes.c_long
        self.comctl32.ImageList_GetIcon.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.UINT]
        self.comctl32.ImageList_GetIcon.restype = wintypes.HANDLE
        self.user32.GetIconInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(ICONINFO)]
        self.user32.DestroyIcon.argtypes = [wintypes.HANDLE]
        self.user32.GetDC.restype, self.user32.GetDC.argtypes = wintypes.HDC, [wintypes.HWND]
        self.user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        self.gdi32.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p]
        self.gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HANDLE, wintypes.UINT, wintypes.UINT,
                                         ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
        self.gdi32.DeleteObject.argtypes = [wintypes.HANDLE]

    def _file_info(self, path: str, flags: int):
        """SHGetFileInfoW de um arquivo ou de um item do shell (shell:AppsFolder\\...). Devolve (ok, info)."""
        sfi = SHFILEINFOW()
        size = ctypes.sizeof(sfi)
        if not path.lower().startswith(SHELL_PREFIX):
            return bool(self.shell32.SHGetFileInfoW(ctypes.cast(ctypes.c_wchar_p(path), ctypes.c_void_p),
                                                    0, ctypes.byref(sfi), size, flags)), sfi
        pidl = ctypes.c_void_p()
        if self.shell32.SHParseDisplayName(path, None, ctypes.byref(pidl), 0, None) != 0 or not pidl.value:
            return False, sfi
        try:
            ok = self.shell32.SHGetFileInfoW(pidl, 0, ctypes.byref(sfi), size, flags | SHGFI_PIDL)
            return bool(ok), sfi
        finally:
            self.ole32.CoTaskMemFree(pidl)

    def jumbo_hicon(self, path: str):
        """HICON de até 256 px pela lista de imagens do sistema; None se indisponível."""
        ok, sfi = self._file_info(path, SHGFI_SYSICONINDEX)
        if not ok:
            return None
        himl = ctypes.c_void_p()
        if self.shell32.SHGetImageList(SHIL_JUMBO, ctypes.byref(IID_IImageList), ctypes.byref(himl)) != 0:
            return None
        return self.comctl32.ImageList_GetIcon(himl, sfi.iIcon, ILD_TRANSPARENT) if himl.value else None

    def large_hicon(self, path: str):
        """HICON grande (32 px) do shell: alternativa quando a lista jumbo não está disponível."""
        ok, sfi = self._file_info(path, SHGFI_ICON | SHGFI_LARGEICON)
        return sfi.hIcon if ok and sfi.hIcon else None

    def hicon_image(self, hicon):
        from PIL import Image

        info = ICONINFO()
        if not self.user32.GetIconInfo(hicon, ctypes.byref(info)) or not info.hbmColor:
            return None
        try:
            bm = BITMAP()
            self.gdi32.GetObjectW(info.hbmColor, ctypes.sizeof(BITMAP), ctypes.byref(bm))
            w, h = bm.bmWidth, bm.bmHeight
            img = Image.frombuffer("RGBA", (w, h), _bitmap_bgra(self.gdi32, self.user32, info.hbmColor, w, h),
                                   "raw", "BGRA", 0, 1)
            if img.getchannel("A").getextrema() == (0, 0) and info.hbmMask:  # ícone antigo, sem canal alfa
                mask = Image.frombuffer("RGBA", (w, h),
                                        _bitmap_bgra(self.gdi32, self.user32, info.hbmMask, w, h),
                                        "raw", "BGRA", 0, 1).convert("L")
                img.putalpha(mask.point(lambda v: 0 if v > 127 else 255))
            return img
        finally:
            if info.hbmColor:
                self.gdi32.DeleteObject(info.hbmColor)
            if info.hbmMask:
                self.gdi32.DeleteObject(info.hbmMask)


_win: _Win | None = None


def icon_png(path: str) -> bytes | None:
    """PNG (RGBA, até MAX_SIDE px) do ícone de `path`, ou None se não for possível extrair."""
    global _win
    if sys.platform != "win32":
        return None
    _win = _win or _Win()
    inited = _win.ole32.CoInitialize(None) in (0, 1)  # S_OK / S_FALSE
    try:
        for getter in (_win.jumbo_hicon, _win.large_hicon):
            hicon = None
            try:
                hicon = getter(path)
                img = _win.hicon_image(hicon) if hicon else None
                img = fit_logo(img) if img is not None else None
            except Exception:
                img = None  # a lista jumbo pode falhar em alguns sistemas: cai para o ícone de 32 px
            finally:
                if hicon:
                    _win.user32.DestroyIcon(hicon)
            if img is not None:
                out = io.BytesIO()
                img.save(out, "PNG", optimize=True)
                return out.getvalue()
        return None
    finally:
        if inited:
            _win.ole32.CoUninitialize()
