"""Extração do ícone de um executável/atalho do Windows como PNG (Shell API + GDI via ctypes)."""
import ctypes
import io
import sys
from ctypes import wintypes

SHGFI_ICON, SHGFI_LARGEICON = 0x100, 0x0
DIB_RGB_COLORS, BI_RGB = 0, 0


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


def icon_png(path: str) -> bytes | None:
    """PNG (RGBA) do ícone grande de `path`, ou None se não for possível extrair."""
    if sys.platform != "win32":
        return None
    from PIL import Image

    shell32, user32, gdi32 = ctypes.windll.shell32, ctypes.windll.user32, ctypes.windll.gdi32
    ole32 = ctypes.windll.ole32
    shell32.SHGetFileInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(SHFILEINFOW),
                                       wintypes.UINT, wintypes.UINT]
    shell32.SHGetFileInfoW.restype = ctypes.c_size_t
    user32.GetIconInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(ICONINFO)]
    user32.DestroyIcon.argtypes = [wintypes.HANDLE]
    user32.GetDC.restype, user32.GetDC.argtypes = wintypes.HDC, [wintypes.HWND]
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    gdi32.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p]
    gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HANDLE, wintypes.UINT, wintypes.UINT,
                                ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    gdi32.DeleteObject.argtypes = [wintypes.HANDLE]

    inited = ole32.CoInitialize(None) in (0, 1)  # S_OK / S_FALSE
    hicon = None
    info = ICONINFO()
    try:
        sfi = SHFILEINFOW()
        if not shell32.SHGetFileInfoW(path, 0, ctypes.byref(sfi), ctypes.sizeof(sfi),
                                      SHGFI_ICON | SHGFI_LARGEICON) or not sfi.hIcon:
            return None
        hicon = sfi.hIcon
        if not user32.GetIconInfo(hicon, ctypes.byref(info)) or not info.hbmColor:
            return None
        bm = BITMAP()
        gdi32.GetObjectW(info.hbmColor, ctypes.sizeof(BITMAP), ctypes.byref(bm))
        w, h = bm.bmWidth, bm.bmHeight
        img = Image.frombuffer("RGBA", (w, h), _bitmap_bgra(gdi32, user32, info.hbmColor, w, h),
                               "raw", "BGRA", 0, 1)
        if img.getchannel("A").getextrema() == (0, 0) and info.hbmMask:  # ícone antigo, sem canal alfa
            mask = Image.frombuffer("RGBA", (w, h), _bitmap_bgra(gdi32, user32, info.hbmMask, w, h),
                                    "raw", "BGRA", 0, 1).convert("L")
            img.putalpha(mask.point(lambda v: 0 if v > 127 else 255))
        out = io.BytesIO()
        img.save(out, "PNG")
        return out.getvalue()
    finally:
        if info.hbmColor:
            gdi32.DeleteObject(info.hbmColor)
        if info.hbmMask:
            gdi32.DeleteObject(info.hbmMask)
        if hicon:
            user32.DestroyIcon(hicon)
        if inited:
            ole32.CoUninitialize()
