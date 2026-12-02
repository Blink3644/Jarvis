"""Hover descriptions: a small box with a short explanation appears after the mouse rests on a widget.

    tip(widget, "What this does")      # also works on customtkinter widgets (binds their inner parts too)
"""
import logging

from . import style

log = logging.getLogger(__name__)

DELAY_MS = 450          # how long the mouse must rest before the box shows
WRAP = 300              # text width in pixels


def _colour(c):
    """customtkinter colours are (light, dark) pairs; plain Tk needs one."""
    if isinstance(c, (tuple, list)):
        try:
            import customtkinter as ctk
            return c[1] if ctk.get_appearance_mode() == "Dark" else c[0]
        except Exception:
            return c[0]
    return c


class Tip:
    def __init__(self, widget, text):
        self.widget, self.text, self.box, self.job = widget, text, None, None
        for w in self._parts(widget):
            w.bind("<Enter>", self._enter, add="+")
            w.bind("<Leave>", self._leave, add="+")
            w.bind("<ButtonPress>", self._leave, add="+")

    @staticmethod
    def _parts(widget):
        """The widget and everything inside it (a customtkinter widget is a frame with a canvas and labels)."""
        out, todo = [], [widget]
        while todo:
            w = todo.pop()
            out.append(w)
            try:
                todo.extend(w.winfo_children())
            except Exception:
                pass
        return out

    def _enter(self, _e=None):
        self._cancel()
        try:
            self.job = self.widget.after(DELAY_MS, self.show)
        except Exception:
            pass

    def _leave(self, _e=None):
        self._cancel()
        self.hide()

    def _cancel(self):
        if self.job is not None:
            try:
                self.widget.after_cancel(self.job)
            except Exception:
                pass
            self.job = None

    def show(self):
        import tkinter as tk
        self.job = None
        if self.box is not None or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            box = tk.Toplevel(self.widget)
            box.wm_overrideredirect(True)
            box.attributes("-topmost", True)
            frame = tk.Frame(box, bg=_colour(style.FIELD_BORDER), padx=1, pady=1)
            frame.pack()
            tk.Label(frame, text=self.text, justify="left", wraplength=WRAP, bg=_colour(style.INNER_BG),
                     fg=_colour(style.TEXT), padx=10, pady=7, font=(style.FONT_FAMILY or "Segoe UI", 9)).pack()
            box.update_idletasks()
            # keep it on screen
            sw, sh = box.winfo_screenwidth(), box.winfo_screenheight()
            x = min(x, sw - box.winfo_reqwidth() - 8)
            if y + box.winfo_reqheight() > sh - 8:
                y = self.widget.winfo_rooty() - box.winfo_reqheight() - 6
            box.geometry(f"+{max(0, x)}+{max(0, y)}")
            self.box = box
        except Exception:
            log.debug("tooltip failed", exc_info=True)

    def hide(self):
        if self.box is not None:
            try:
                self.box.destroy()
            except Exception:
                pass
            self.box = None


def tip(widget, text):
    """Give `widget` a hover description. Returns the Tip (or None if Tk refused)."""
    try:
        return Tip(widget, text)
    except Exception:
        log.debug("could not add a tooltip", exc_info=True)
        return None
