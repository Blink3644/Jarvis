"""Windows: show a Pillow RGBA picture as a per-pixel see-through window (UpdateLayeredWindow).

This is what makes the pop-up's rounded corners, glows and soft edges blend smoothly with whatever
is behind it, with no jagged edge. Windows only; overlay.py falls back to a plain canvas elsewhere.
"""
import ctypes
import sys

if sys.platform == "win32":
    from ctypes import wintypes

    class BLENDFUNCTION(ctypes.Structure):
        _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                    ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    _u32, _g32 = ctypes.windll.user32, ctypes.windll.gdi32
    _u32.GetDC.argtypes, _u32.GetDC.restype = [wintypes.HWND], wintypes.HDC
    _u32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    _g32.CreateCompatibleDC.argtypes, _g32.CreateCompatibleDC.restype = [wintypes.HDC], wintypes.HDC
    _g32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
                                      ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
    _g32.CreateDIBSection.restype = wintypes.HBITMAP
    _g32.SelectObject.argtypes, _g32.SelectObject.restype = [wintypes.HDC, wintypes.HGDIOBJ], wintypes.HGDIOBJ
    _g32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    _g32.DeleteDC.argtypes = [wintypes.HDC]
    _u32.UpdateLayeredWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.c_void_p, ctypes.c_void_p,
                                         wintypes.HDC, ctypes.c_void_p, wintypes.COLORREF, ctypes.c_void_p,
                                         wintypes.DWORD]
    _u32.UpdateLayeredWindow.restype = wintypes.BOOL
    _get = getattr(_u32, "GetWindowLongPtrW", _u32.GetWindowLongW)
    _set = getattr(_u32, "SetWindowLongPtrW", _u32.SetWindowLongW)
    _get.argtypes, _get.restype = [wintypes.HWND, ctypes.c_int], ctypes.c_ssize_t
    _set.argtypes, _set.restype = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t], ctypes.c_ssize_t


def available():
    return sys.platform == "win32"


def update(hwnd, img, alpha=1.0):
    """Put img (RGBA) on the layered window hwnd, keeping its position. Raises OSError on failure."""
    if not available():
        raise OSError("layered windows need Windows")
    GWL_EXSTYLE, WS_EX_LAYERED = -20, 0x80000
    style = _get(hwnd, GWL_EXSTYLE)
    if not style & WS_EX_LAYERED:
        _set(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED)
    w, h = img.size
    data = img.convert("RGBa").tobytes("raw", "BGRa")          # premultiplied, as Windows wants
    screen = _u32.GetDC(None)
    mem = _g32.CreateCompatibleDC(screen)
    bmi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    bits = ctypes.c_void_p()
    hbmp = _g32.CreateDIBSection(screen, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
    try:
        if not hbmp or not bits:
            raise OSError("CreateDIBSection failed")
        ctypes.memmove(bits, data, len(data))
        old = _g32.SelectObject(mem, hbmp)
        size, src = wintypes.SIZE(w, h), wintypes.POINT(0, 0)
        blend = BLENDFUNCTION(0, 0, max(0, min(255, int(255 * alpha))), 1)   # AC_SRC_OVER, AC_SRC_ALPHA
        ok = _u32.UpdateLayeredWindow(hwnd, screen, None, ctypes.byref(size), mem, ctypes.byref(src), 0,
                                      ctypes.byref(blend), 2)                # ULW_ALPHA
        _g32.SelectObject(mem, old)
        if not ok:
            raise OSError("UpdateLayeredWindow failed (%d)" % ctypes.GetLastError())
    finally:
        if hbmp:
            _g32.DeleteObject(hbmp)
        _g32.DeleteDC(mem)
        _u32.ReleaseDC(None, screen)
