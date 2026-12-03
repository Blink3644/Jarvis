"""A picture that pops up over everything for a few seconds (used for jumpscares from a linked PC).

Smooth and see-through: drawn with Pillow (halo-free resize, rounded corners from a 4x supersampled mask),
shown as a per-pixel alpha layered window (layered.py), so transparent PNGs keep their holes and
the edges have no jagged pixels. Clicks pass through it to whatever is underneath; it never takes focus.
Esc closes it (a key listener that only watches, so the game still gets the key). It fades out by itself.
Runs on the overlay's Tk thread. Windows only; elsewhere it does nothing. No graphics card needed.
"""
import logging
import time

from jarvis.core.ui import layered

log = logging.getLogger(__name__)

MARGIN = 24
SHOW_S = 4.0
FADE_IN_S = 0.12
FADE_OUT_S = 0.4
FRAME_MS = 30
MAX_UPSCALE = 2.0


def scare_rect(img_w: int, img_h: int, screen: tuple[int, int, int, int], size: str) -> tuple[int, int, int, int]:
    """(x, y, w, h) of the picture on the monitor `screen` = (left, top, right, bottom). Aspect kept.
    small: <= 15 % of the screen height, top-right corner. medium: fits 40 % of the screen, centred.
    fit: as big as fits the screen (minus a margin), centred. Never blown up more than 2x."""
    left, top, right, bottom = screen
    sw, sh = right - left, bottom - top
    if size == "small":
        box_w, box_h = sw * 0.3, sh * 0.15
    elif size == "fit":
        box_w, box_h = sw - 2 * MARGIN, sh - 2 * MARGIN
    else:
        box_w, box_h = sw * 0.4, sh * 0.4
    k = min(box_w / img_w, box_h / img_h, MAX_UPSCALE)
    w, h = max(1, round(img_w * k)), max(1, round(img_h * k))
    if size == "small":
        return right - MARGIN - w, top + MARGIN, w, h
    return left + (sw - w) // 2, top + (sh - h) // 2, w, h


def render(img, w: int, h: int, see_through: int):
    """The picture at w x h with soft rounded corners; alpha = its own alpha x corners x (1 - see-through)."""
    from PIL import Image, ImageChops, ImageDraw
    src = img.convert("RGBA")
    # BOX when shrinking, BILINEAR when enlarging: smooth, and unlike LANCZOS they never "ring", which would
    # leave a faint light halo along hard edges of transparent PNGs. (Pillow premultiplies alpha itself.)
    out = src.resize((w, h), Image.BOX if w <= src.width else Image.BILINEAR)
    r = max(2, round(min(w, h) * 0.04))
    mask = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), radius=r * 4, fill=255)
    mask = mask.resize((w, h), Image.BOX)          # 4x4 average: 17 smooth edge shades, no ringing
    keep = max(0, min(100, 100 - int(see_through)))
    level = Image.new("L", (w, h), round(255 * keep / 100))
    alpha = ImageChops.multiply(ImageChops.multiply(out.getchannel("A"), mask), level)
    out.putalpha(alpha)
    return out


def _monitor_of_foreground():
    """(left, top, right, bottom) of the monitor with the window in front (the game), or None."""
    import ctypes
    from ctypes import wintypes

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]
    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = wintypes.HWND
    u.MonitorFromWindow.argtypes, u.MonitorFromWindow.restype = [wintypes.HWND, wintypes.DWORD], wintypes.HANDLE
    u.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
    mon = u.MonitorFromWindow(u.GetForegroundWindow(), 2)          # MONITOR_DEFAULTTONEAREST
    info = MONITORINFO(ctypes.sizeof(MONITORINFO))
    if not mon or not u.GetMonitorInfoW(mon, ctypes.byref(info)):
        return None
    r = info.rcMonitor
    return r.left, r.top, r.right, r.bottom


class ScareWindow:
    def __init__(self, root, clock=time.monotonic):
        self.root = root
        self.clock = clock
        self.win = None
        self.frame = None
        self.started = 0.0
        self.closing_at = None
        self._listener = None
        self._job = None
        self.esc_pressed = False

    def show(self, img, size: str, see_through: int) -> None:
        if not layered.available():
            log.info("jumpscare received, but pop-up pictures need Windows")
            return
        import tkinter as tk
        try:
            screen = _monitor_of_foreground() or (0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight())
            x, y, w, h = scare_rect(img.width, img.height, screen, size)
            self.frame = render(img, w, h, see_through)
            if self.win is None:
                self.win = tk.Toplevel(self.root)
                self.win.overrideredirect(True)
                self.win.attributes("-topmost", True)
            self.win.geometry(f"{w}x{h}+{x}+{y}")
            self.win.deiconify()
            self.win.update_idletasks()
            from jarvis.core.ui.overlay import _clickthrough
            _clickthrough(self._hwnd(), True)
            self.win.attributes("-topmost", True)
            self.started, self.closing_at, self.esc_pressed = self.clock(), None, False
            self._watch_esc()
            if self._job is None:
                self._tick()
        except Exception:
            log.exception("jumpscare pop-up failed")
            self.close(now=True)

    def close(self, now=False) -> None:
        """Esc or timeout: fade out (now=True: hide at once)."""
        if now:
            self._stop_esc()
            if self._job is not None:
                try:
                    self.root.after_cancel(self._job)
                except Exception:
                    pass
                self._job = None
            if self.win is not None:
                try:
                    self.win.withdraw()
                except Exception:
                    pass
            return
        if self.closing_at is None:
            self.closing_at = self.clock()

    def alpha_at(self, t: float) -> float:
        """How visible the whole picture is at time t (fade in, hold, fade out)."""
        if self.closing_at is not None:
            return max(0.0, 1 - (t - self.closing_at) / FADE_OUT_S)
        return min(1.0, (t - self.started) / FADE_IN_S)

    def _tick(self):
        self._job = None
        if self.win is None:
            return
        t = self.clock()
        if self.esc_pressed:
            self.close()
        if self.closing_at is None and t - self.started >= SHOW_S:
            self.closing_at = t
        a = self.alpha_at(t)
        if a <= 0:
            return self.close(now=True)
        try:
            layered.update(self._hwnd(), self.frame, a)
        except Exception:
            log.exception("jumpscare draw failed")
            return self.close(now=True)
        self._job = self.root.after(FRAME_MS, self._tick)

    def _hwnd(self):
        import ctypes
        hwnd = self.win.winfo_id()
        return ctypes.windll.user32.GetParent(hwnd) or hwnd

    def _watch_esc(self):
        if self._listener is not None:
            return
        try:
            from pynput import keyboard

            def press(key):
                if key == keyboard.Key.esc:
                    self.esc_pressed = True             # read by _tick on the Tk thread (Tk isn't thread-safe)
            self._listener = keyboard.Listener(on_press=press, suppress=False)   # watch only
            self._listener.daemon = True
            self._listener.start()
        except Exception:
            log.info("Esc key watch unavailable; the picture still fades by itself", exc_info=True)
            self._listener = None

    def _stop_esc(self):
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None
