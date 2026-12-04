"""On-screen overlay: the pop-up panel Jarvis shows while it listens, thinks and speaks.

How it looks is up to the chosen look in looks.py (Arc Reactor, Holo Glass, Tactical, Waveform,
Orbit, Neon, Minimal).

Implements the same UI interface as ConsoleUI. Every public method is thread-safe: it only puts a
job on a queue, and the Tk thread (started by start()) applies it. Idle = no animation, hidden =
nothing drawn, so it costs nothing in games.
"""
import logging
import math
import queue
import threading
import time

from jarvis.core.ui import layered, looks

log = logging.getLogger(__name__)

MAX_SHOWN = 1500                      # characters of a reply shown at once (the end of it)
STATE_COLORS = looks.STATE_COLORS
PREVIEW_S = 6                         # how long Settings' "Preview" shows a look
PREVIEW_TEXT = ("Good evening, sir. This is how I'll look when I talk to you. "
                "Pick the look you like and press Save.")
STATUS_TO_ORB = {"idle": "idle", "listen": "listening", "ptt": "listening", "followup": "listening",
                 "followup_heard": "thinking", "busy": "thinking", "mic_lost": "idle"}
MOVE_HINT = ("Drag me where you want me, or drag my left or right edge to make me wider or narrower. "
             "Double-click or right-click me when you're done.")
SIZES = (75, 150)                     # Settings > Look > Size: smallest and biggest, in %
EDGE = 12                             # px from the left/right side that grab the edge to resize (move mode)
STATUS_LABEL = {"listen": "Go ahead, I'm listening.", "ptt": "Go ahead, I'm listening.",
                "followup": "Still listening...", "busy": "Working on it...", "mic_lost": "Microphone missing"}


class AutoHide:
    """Decides when the panel should disappear. Clock is injectable for tests."""

    def __init__(self, hide_s=8, clock=time.monotonic):
        self.hide_s = hide_s
        self.clock = clock
        self.deadline = None
        self.hold = False

    def touch(self, text_len=0):
        extra = min(max(text_len - 120, 0) / 40.0, 20.0)   # +1 s per 40 chars past 120, max +20 s
        self.deadline = self.clock() + self.hide_s + extra

    def expired(self):
        return (not self.hold) and self.deadline is not None and self.clock() >= self.deadline

    def clear(self):
        self.deadline = None


def clamp_pos(x, y, size, bounds, keep=60):
    """Keep at least `keep` px of the panel on the desktop, so a saved spot from an unplugged
    monitor or a changed resolution can't leave it lost off screen. bounds = (left, top, right, bottom)."""
    w, h = size
    left, top, right, bottom = bounds
    x = min(max(x, left - w + keep), right - keep)
    y = min(max(y, top), bottom - min(h, keep))
    return int(x), int(y)


def clamp_size(v):
    """The pop-up size setting as a whole percent from 75 to 150, in steps of 5 (100 if unreadable)."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return 100
    if v != v:                                       # NaN
        return 100
    return int(max(SIZES[0], min(SIZES[1], 5 * round(v / 5))))


def keep_corner(pos, old, new, bounds):
    """Where the panel goes when its size changes: the corner nearest the screen's edge stays put.
    A panel on the right half grows to the left, one on the bottom half grows upward, so it never
    slides off screen. pos: [x, y] top-left; old, new: (w, h); bounds: (left, top, right, bottom)."""
    x, y = pos
    left, top, right, bottom = bounds
    if x + old[0] / 2 > (left + right) / 2:
        x += old[0] - new[0]
    if y + old[1] / 2 > (top + bottom) / 2:
        y += old[1] - new[1]
    return int(round(x)), int(round(y))


def make_dpi_aware(windll="auto"):
    """Use real screen pixels from the start (Windows display scaling 125 %, 150 % ...).
    customtkinter switches this on anyway when the settings window first opens, so before this
    the panel's saved spot was sometimes in scaled pixels and sometimes in real ones, and it moved
    on the next start. Same mode customtkinter uses (2 = per monitor), so its own call changes nothing."""
    if windll == "auto":
        try:
            import ctypes
            windll = ctypes.windll
        except (ImportError, AttributeError):        # not Windows
            return
    if windll is None:
        return
    try:
        windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        log.debug("could not set DPI awareness (already set, or Windows 7)", exc_info=True)


def _clickthrough(hwnd, on):
    try:
        import ctypes
        u = ctypes.windll.user32
        GWL_EXSTYLE, LAYERED, TRANSPARENT, TOOL, NOACT = -20, 0x80000, 0x20, 0x80, 0x08000000
        get = getattr(u, "GetWindowLongPtrW", u.GetWindowLongW)
        setl = getattr(u, "SetWindowLongPtrW", u.SetWindowLongW)
        style = get(hwnd, GWL_EXSTYLE) | LAYERED | TOOL | NOACT
        style = (style | TRANSPARENT) if on else (style & ~TRANSPARENT)
        setl(hwnd, GWL_EXSTYLE, style)
    except Exception:
        log.debug("click-through failed", exc_info=True)


class Overlay:
    def __init__(self, cfg, on_moved=None, clock=time.monotonic, offscreen=False, on_move_done=None):
        self.cfg = cfg
        self.on_moved = on_moved
        self.on_move_done = on_move_done      # called when the user ends move mode on the panel itself
        self.clock = clock
        self.offscreen = offscreen          # tests: place the window far off screen
        self.q = queue.Queue()
        self.thread = None
        self.ready = threading.Event()
        self.failed = False
        self.root = None
        # state (touched only on the Tk thread)
        self.visible = False
        self.orb = "idle"
        self.level = 0.0
        self.speaking = False
        self.move_mode = False
        self.user_line = ""
        self.reply = ""
        self.label = ""
        self.size = (400, 80)
        self.notice_on = False              # the text on show is a notice (limit hit, error...)
        self.preview = None                 # (look key, end time) while Settings previews a look
        self.look = None
        self._last_ctx = None
        self._saved_text = ("", "", False, "idle")
        self.layered = layered.available()  # Windows: per-pixel see-through window (smooth edges)
        self.k = 1.0                        # display scale (125 %, 150 % ... in Windows display settings)
        self._size_due = None               # a Size slider value waiting to be drawn (see _apply_size)
        self._photo = None
        self._img_item = None
        self.hider = AutoHide(cfg.get("overlay_hide_s", 8), clock)
        self._anim = False
        self._drag = None
        self._smooth_level = 0.0
        self._frame_ms = 20
        self._resize = None                 # (edge "l"/"r", press x, start width px, start window x) while resizing
        self._resize_due = None

    # ---------- public, thread-safe ----------
    def start(self, timeout=5):
        if self.thread:
            return not self.failed
        self.thread = threading.Thread(target=self._run, name="overlay", daemon=True)
        self.thread.start()
        self.ready.wait(timeout)
        return not self.failed

    def stop(self):
        self.q.put(("quit",))

    def _put(self, *job):
        self.q.put(job)

    def call(self, fn):
        """Run fn() on the panel's Tk thread (used to open the settings window)."""
        self._put("call", fn)

    def jumpscare(self, image, size, see_through):
        """Pop a picture up over everything for a few seconds (from a linked PC, or Settings' preview)."""
        def show():
            if self.root is None:
                return
            if getattr(self, "_scare", None) is None:
                from jarvis.core.ui.scare import ScareWindow
                self._scare = ScareWindow(self.root)
            self._scare.show(image, size, see_through)
        self.call(show)

    def status(self, state):
        self._put("status", state)

    def user_text(self, text):
        self._put("user", text)

    def reply_text(self, chunk, final=False):
        self._put("reply", chunk, final)

    def notice(self, msg):
        self._put("notice", msg)

    def set_speaking(self, on):
        self._put("speaking", bool(on))

    def set_level(self, level):
        self.level = max(0.0, min(1.0, float(level)))   # plain float write; safe from any thread

    def set_move_mode(self, on):
        self._put("move", bool(on))

    def set_theme(self, name):
        self._put("theme", name)

    def set_size(self, percent):
        """Settings > Look > Size moved: grow or shrink the whole panel evenly and show it."""
        self._put("size", clamp_size(percent))

    def preview_look(self, name, side=None):
        """Show a look for a few seconds with sample text (Settings' Preview button). Saves nothing.
        side ("left"/"right") previews the orb on that side; None keeps the saved side."""
        self._put("preview", name, side)

    # ---------- Tk thread ----------
    def _run(self):
        try:
            import tkinter as tk
            make_dpi_aware()                      # before the first window: see make_dpi_aware
            self.root = tk.Tk()
            self.root.withdraw()
            self.root.overrideredirect(True)
            self.root.attributes("-topmost", True)
            self.canvas = tk.Canvas(self.root, highlightthickness=0, bd=0)
            self.canvas.pack(fill="both", expand=True)
            self.canvas.bind("<ButtonPress-1>", self._press)
            self.canvas.bind("<B1-Motion>", self._motion)
            self.canvas.bind("<ButtonRelease-1>", self._release)
            self.canvas.bind("<Double-Button-1>", self._finish_move)
            self.canvas.bind("<ButtonPress-3>", self._finish_move)
            self.canvas.bind("<Motion>", self._hover)
            try:
                self.k = max(1.0, min(3.0, self.root.winfo_fpixels("1i") / 96.0))
            except Exception:
                self.k = 1.0
            self._apply_theme()
        except Exception:
            log.exception("overlay could not start (no display?)")
            self.failed = True
            self.ready.set()
            return
        self.ready.set()
        self.root.after(30, self._poll)
        try:
            self.root.mainloop()
        except Exception:
            log.exception("overlay loop crashed")
        finally:
            try:
                self.root.destroy()
            except Exception:
                pass

    def _look_key(self):
        if self.preview:
            return self.preview[0]
        key = self.cfg.get("theme", "hud")
        return key if key in looks.LOOKS else "hud"

    def _make_look(self, width=None):
        """The chosen look at the user's saved width for it, with the orb on the chosen side."""
        key = self._look_key()
        if width is None:
            widths = self.cfg.get("overlay_widths")
            width = widths.get(key) if isinstance(widths, dict) else None
        try:
            width = float(width) if width else None
        except (TypeError, ValueError):
            width = None
        side = (self.preview[2] if self.preview and len(self.preview) > 2 else None) or self.cfg.get("orb_side")
        return looks.get(key, width, side == "right")

    def _apply_theme(self):
        self.look = self._make_look()
        self.canvas.configure(bg=looks.OUTSIDE)
        if not self.layered:                  # the layered window carries its own see-through
            try:
                self.root.attributes("-alpha", self.look.alpha)
            except Exception:
                pass
        self._redraw()

    def _poll(self):
        if self.root is None:
            return
        try:
            while True:
                self._handle(self.q.get_nowait())
                if self.root is None:
                    return
        except queue.Empty:
            pass
        except Exception:
            log.exception("overlay job failed")
        if self._size_due is not None:
            self._apply_size()
        if self.preview and self.clock() >= self.preview[1]:
            self._end_preview()
        if self.visible and self.hider.expired():
            self._hide()
        self.root.after(30 if self.visible else 60, self._poll)

    def _handle(self, job):
        kind = job[0]
        if kind == "quit":
            self.root.quit()
            self.root = None
        elif kind == "status":
            s = job[1]
            self.label = STATUS_LABEL.get(s, "")
            if s in STATUS_LABEL:
                self.notice_on = False
            self.orb = "speaking" if self.speaking else STATUS_TO_ORB.get(s, "idle")
            self.hider.hold = s in ("listen", "ptt", "followup", "busy") or self.speaking
            if not self.hider.hold:
                self.hider.touch(len(self.reply))
            if s in STATUS_LABEL or self.visible:
                self._show()
        elif kind == "user":
            self.user_line, self.reply, self.notice_on = job[1], "", False
            self._show()
        elif kind == "reply":
            if job[1]:
                self.reply += job[1]
            if self.cfg.get("reply_mode", "both") != "spoken" or self.visible:
                self._show()
            if job[2]:
                self.hider.touch(len(self.reply))
        elif kind == "notice":
            self.user_line, self.reply, self.notice_on = "", job[1], True
            self._show()
            self.hider.touch(len(job[1]))
        elif kind == "speaking":
            self.speaking = job[1]
            self.orb = "speaking" if job[1] else "idle"
            self.hider.hold = job[1]
            if not job[1]:
                self.hider.touch(len(self.reply))
            if job[1]:
                self.notice_on = False
            if self.visible:
                self._redraw()                # header word and colours follow the state
                self._start_anim()
        elif kind == "move":
            self._set_move(job[1])
        elif kind == "call":
            job[1]()
        elif kind == "theme":
            self.cfg["theme"] = job[1]
            self.preview = None
            self._apply_theme()
            self._place()
        elif kind == "preview":
            self._start_preview(job[1], job[2] if len(job) > 2 else None)
        elif kind == "size":
            self._size_due = job[1]       # drawn once per poll, so a fast slider drag doesn't pile up redraws

    def _start_preview(self, key, side=None):
        if not self.preview:              # a preview already on show keeps the real text it will put back
            self._saved_text = (self.user_line, self.reply, self.speaking, self.orb)
        self.preview = (key if key in looks.LOOKS else "hud", self.clock() + PREVIEW_S, side)
        self.user_line, self.reply = "what do you look like?", PREVIEW_TEXT
        self.speaking, self.orb = True, "speaking"
        self._apply_theme()
        self._show()
        self.hider.hold = True

    def _scale(self):
        """Pixels per panel unit: the Windows display scale times the Size setting."""
        return self.k * clamp_size(self.cfg.get("overlay_size", 100)) / 100

    def _apply_size(self):
        """Redraw at the new size (drawn afresh, never a stretched picture, so it stays smooth), keep the
        corner nearest the screen edge in place, and show the panel so the user sees the size."""
        percent, self._size_due = self._size_due, None
        before = self._scale()
        self.cfg["overlay_size"] = percent
        key = self.preview[0] if self.preview else self._look_key()
        side = self.preview[2] if self.preview and len(self.preview) > 2 else None
        self._start_preview(key, side)            # sample text, so every size is judged on the same reply
        pos = self.cfg.get("overlay_pos")
        if isinstance(pos, (list, tuple)) and len(pos) == 2:
            try:
                # the panel scales evenly (same line breaks), so its old size is the new one scaled back
                w, h = self.size
                old = (w * before / self._scale(), h * before / self._scale())
                x, y = keep_corner((int(pos[0]), int(pos[1])), old, self.size, self._desktop())
                self.cfg["overlay_pos"] = list(clamp_pos(x, y, self.size, self._desktop()))
                self._place()
            except (TypeError, ValueError):
                pass

    def _end_preview(self):
        self.preview = None
        self.user_line, self.reply, self.speaking, self.orb = self._saved_text
        self.hider.hold = False
        self._apply_theme()
        self._hide()

    def _set_move(self, on):
        if on == self.move_mode:
            return
        self.move_mode = on
        self.hider.hold = on
        self._show()                      # redraw with (or without) the drag hint
        if not on:
            self.hider.touch(0)
        self._set_clickthrough()

    def _text_block(self):
        if self.move_mode:
            return [("fg", MOVE_HINT)]
        parts = []
        if self.user_line:
            parts.append(("dim", "You: " + self.user_line))
        body = self.reply[-MAX_SHOWN:]
        if body:
            parts.append(("fg", body))
        elif self.label:
            parts.append(("dim", self.label))
        return parts

    def _ctx(self):
        """What the look needs to draw: state, header word, question, body."""
        state = "speaking" if self.speaking else self.orb
        if self.notice_on and state == "idle":
            state = "notice"
        word = "move" if self.move_mode else state
        body, body_dim = "", False
        for kind, text in self._text_block():
            if text.startswith("You: ") and kind == "dim":
                continue
            body, body_dim = text, (kind == "dim")
        return {"state": state, "word": looks.WORDS.get(word, ""), "user": "" if self.move_mode else self.user_line,
                "body": body, "body_dim": body_dim, "move": self.move_mode}

    def _redraw(self):
        """Repaint the still parts (only on content change, never per animation frame)."""
        if self.look is None:
            self.look = self._make_look()
        self._last_ctx = self._ctx()
        self.look.render(self._last_ctx, self._scale())
        self.size = self.look.size
        self.canvas.configure(width=self.size[0], height=self.size[1])
        self._present(self.clock())

    def _level(self):
        if self.preview:                  # no real voice during a preview: fake a lively one
            target = 0.45 + 0.4 * abs(math.sin(self.clock() * 5.3) * math.cos(self.clock() * 2.1))
        else:
            target = self.level
        # ease toward the newest level, so voice meters glide instead of jumping between audio chunks
        self._smooth_level += (target - self._smooth_level) * (0.45 if target > self._smooth_level else 0.2)
        return self._smooth_level

    def _present(self, phase):
        """Put the current picture on screen: a layered window on Windows, else a canvas image."""
        img = self.look.compose(phase, self._level())
        if img is None:
            return
        if self.layered:
            try:
                layered.update(self._hwnd(), img, self.look.alpha)
                return
            except Exception:
                log.warning("smooth see-through panel unavailable, using a plain one", exc_info=True)
                self.layered = False
                try:
                    self.root.attributes("-alpha", self.look.alpha)
                except Exception:
                    pass
        from PIL import Image, ImageTk
        flat = Image.new("RGBA", img.size, looks.rgba(looks.OUTSIDE))
        flat.alpha_composite(img)
        if self._photo is not None and (self._photo.width(), self._photo.height()) == img.size:
            self._photo.paste(flat)
        else:
            self._photo = ImageTk.PhotoImage(flat, master=self.root)
            self.canvas.delete("all")
            self._img_item = self.canvas.create_image(0, 0, image=self._photo, anchor="nw")

    def _hwnd(self):
        import ctypes
        hwnd = self.root.winfo_id()
        return ctypes.windll.user32.GetParent(hwnd) or hwnd

    def _orb_frame(self, phase):
        if self.look is None or not self.look.animated:
            return
        self._present(phase)

    def _start_anim(self):
        if not self._anim and self.visible and self.orb != "idle" and self.look is not None and self.look.animated:
            self._anim = True
            self._tick()

    def _tick(self):
        if self.root is None or not (self.visible and self.orb != "idle"):
            self._anim = False
            if self.root is not None and self.visible:
                self._orb_frame(self.clock())
            return
        start = time.perf_counter()
        self._orb_frame(self.clock())
        cost = (time.perf_counter() - start) * 1000
        # about 50 frames a second while drawing is cheap; drop toward 30 if this PC is busy (games)
        self._frame_ms = 20 if cost < 8 else 33
        self.root.after(max(1, int(self._frame_ms - cost)), self._tick)

    def _pos(self):
        if self.offscreen:
            return -4000, -4000
        pos = self.cfg.get("overlay_pos")
        if isinstance(pos, (list, tuple)) and len(pos) == 2:
            try:
                return clamp_pos(int(pos[0]), int(pos[1]), self.size, self._desktop())
            except (TypeError, ValueError):
                pass
        return self.root.winfo_screenwidth() - self.size[0] - 24, 40

    def _desktop(self):
        """(left, top, right, bottom) of all monitors together (Windows), else the main screen."""
        try:
            import ctypes
            m = ctypes.windll.user32.GetSystemMetrics
            left, top = m(76), m(77)              # SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN
            w, h = m(78), m(79)                   # SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN
            if w > 0 and h > 0:
                return left, top, left + w, top + h
        except Exception:
            pass
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def _place(self):
        w, h = self.size
        if self._drag or self._resize:    # mid-drag: only resize, don't snap back to the old saved spot
            self.root.geometry(f"{w}x{h}")
            return
        x, y = self._pos()
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _show(self):
        self._redraw()
        self._place()
        if not self.visible:
            self.visible = True
            self.root.deiconify()
            self.root.update_idletasks()
            self._set_clickthrough()
            self._present(self.clock())
        if not self.hider.hold:
            self.hider.touch(len(self.reply))
        self.root.attributes("-topmost", True)
        self._start_anim()

    def _hide(self):
        self.visible = False
        self.hider.clear()
        if not self.move_mode:
            self.root.withdraw()

    def _set_clickthrough(self):
        try:
            import ctypes
            hwnd = self.root.winfo_id()
            top = ctypes.windll.user32.GetParent(hwnd) or hwnd
            _clickthrough(top, not self.move_mode)
        except Exception:
            log.debug("click-through unavailable", exc_info=True)

    # ---- dragging and resizing (move mode only; otherwise the window is click-through) ----
    def _edge(self, x):
        """'l' or 'r' when x (px inside the panel) is on a side edge that resizes it, else None."""
        grab = EDGE * self.k
        if x <= grab:
            return "l"
        if x >= self.size[0] - grab:
            return "r"
        return None

    def _hover(self, e):
        if not self.move_mode or self._drag or self._resize:
            return
        try:
            self.canvas.configure(cursor="sb_h_double_arrow" if self._edge(e.x) else "fleur")
        except Exception:
            pass

    def _press(self, e):
        if not self.move_mode:
            return
        edge = self._edge(e.x)
        if edge:
            self._resize = (edge, e.x_root, self.size[0], self.root.winfo_x())
        else:
            self._drag = (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y())

    def _motion(self, e):
        if self.move_mode and self._resize:
            self._resize_to(e.x_root)
        elif self.move_mode and self._drag:
            self.root.geometry(f"+{e.x_root - self._drag[0]}+{e.y_root - self._drag[1]}")

    def _resize_to(self, x_root, final=False):
        """Change the width while an edge is dragged. The opposite edge stays where it is."""
        edge, x0, w0, left0 = self._resize
        dx = x_root - x0
        want = (w0 + dx if edge == "r" else w0 - dx) / self._scale()
        look = self._make_look(want)                      # the look clamps the width to what it allows
        if abs(look.width - self.look.width) < 1 and not final:
            return
        now = time.perf_counter()
        if not final and self._resize_due and now < self._resize_due:
            return                                        # re-render at most ~40 times a second
        self._resize_due = now + 0.025
        self.look = look
        self._redraw()
        w, h = self.size
        x = left0 + w0 - w if edge == "l" else left0
        self.root.geometry(f"{w}x{h}+{x}+{self.root.winfo_y()}")

    def _finish_move(self, e=None):
        if not self.move_mode:
            return
        self._drag = self._resize = None
        self._set_move(False)
        if self.on_move_done:
            try:
                self.on_move_done()
            except Exception:
                log.exception("on_move_done failed")

    def _release(self, e):
        if self.move_mode and self._resize:
            self._resize_to(e.x_root, final=True)
            self._resize = None
            widths = self.cfg.get("overlay_widths")
            widths = dict(widths) if isinstance(widths, dict) else {}
            widths[self._look_key()] = round(self.look.width)   # each look remembers its own width
            self.cfg["overlay_widths"] = widths
            self._drag = (0, 0)                                 # fall through: save the (maybe moved) spot too
        if self.move_mode and self._drag:
            self._drag = None
            x, y = self.root.winfo_x(), self.root.winfo_y()
            self.cfg["overlay_pos"] = [x, y]
            if self.on_moved:
                try:
                    self.on_moved(x, y)
                except Exception:
                    log.exception("on_moved failed")
