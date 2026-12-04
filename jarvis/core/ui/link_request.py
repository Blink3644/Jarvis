"""The "<PC> wants to link with this PC" popup (Jarvis Link).

Shown on top of everything (games too) when another Jarvis PC clicks Link next to this one. The person
here types the 6-digit code that PC shows; typing it is how they say yes. "Not now" closes it, and that
PC can't pop it up again for a minute. Opening it grants nothing: only the typed code links the PCs.
"""
import logging
import threading

from jarvis.core.link import LinkError, link

from . import style

log = logging.getLogger(__name__)

DIGITS = 6
POLL_MS = 120


def spread_digits(text: str, start: int, current: list[str]) -> tuple[list[str], int]:
    """Typed or pasted text in box `start`: fill that box and the ones after it with its digits.
    Returns the new six boxes and the box to focus next. Non-digits ('482 913', '482-913') are skipped."""
    boxes = (list(current) + [""] * DIGITS)[:DIGITS]
    digits = [c for c in str(text or "") if c.isascii() and c.isdigit()]
    if not digits:
        boxes[start] = ""
        return boxes, start
    i = start
    for d in digits:
        if i >= DIGITS:
            break
        boxes[i] = d
        i += 1
    return boxes, min(i, DIGITS - 1)


class LinkRequestPopup:
    def __init__(self, ctk, parent, name, *, open_settings=None, lk=None):
        self.ctk, self.link = ctk, lk or link
        self.open_settings = open_settings
        self.name = name
        self.result = None                  # (ok, text) from the background attempt, read by _poll
        self.busy = False
        top = self.win = ctk.CTkToplevel(parent)
        top.title("Jarvis")
        top.resizable(False, False)
        top.protocol("WM_DELETE_WINDOW", self.not_now)
        try:
            top.attributes("-topmost", True)          # above games in borderless / windowed mode
        except Exception:
            pass
        self.card = ctk.CTkFrame(top, fg_color=style.CARD_BG)
        self.card.pack(fill="both", expand=True, padx=12, pady=12)
        self._ask_view()
        self._place()
        try:
            top.lift()
            top.focus_force()
            self.boxes[0].focus_set()
        except Exception:
            pass
        self._tick()

    # ---- views
    def _clear(self):
        for w in self.card.winfo_children():
            w.destroy()

    def _ask_view(self):
        ctk, c = self.ctk, self.card
        self._clear()
        ctk.CTkLabel(c, text="Jarvis", anchor="w", text_color=style.MUTED,
                     font=style.font(ctk, style.HINT_SIZE)).pack(fill="x", padx=18, pady=(14, 0))
        self.title = ctk.CTkLabel(c, text=f"{self.name} wants to link with this PC", anchor="w", justify="left",
                                  wraplength=380, font=style.font(ctk, 18, bold=True))
        self.title.pack(fill="x", padx=18, pady=(2, 4))
        ctk.CTkLabel(c, text="Type the code it shows. Only link PCs in your home that you trust. You choose "
                             "what it may do afterwards.", anchor="w", justify="left", wraplength=380,
                     text_color=style.MUTED).pack(fill="x", padx=18)
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(pady=(14, 4))
        self.boxes = []
        for i in range(DIGITS):
            if i == 3:
                ctk.CTkFrame(row, fg_color="transparent", width=10, height=1).pack(side="left")
            e = ctk.CTkEntry(row, width=44, height=52, justify="center", border_width=2,
                             font=style.font(ctk, 24, bold=True))
            e.pack(side="left", padx=3)
            e.bind("<KeyRelease>", lambda ev, i=i: self._typed(i, ev))
            e.bind("<Return>", lambda ev: self.link_now())
            self.boxes.append(e)
        self.status = ctk.CTkLabel(c, text="", anchor="w", justify="left", wraplength=380)
        self.status.pack(fill="x", padx=18, pady=(4, 0))
        bar = ctk.CTkFrame(c, fg_color="transparent")
        bar.pack(fill="x", padx=18, pady=(8, 16))
        self.link_button = ctk.CTkButton(bar, text="Link", width=90, command=self.link_now)
        self.link_button.pack(side="right")
        ctk.CTkButton(bar, text="Not now", width=90, **style.SECONDARY, command=self.not_now).pack(side="right",
                                                                                                 padx=8)
        self.timer = ctk.CTkLabel(bar, text="", anchor="w", text_color=style.MUTED,
                                  font=style.font(ctk, style.HINT_SIZE))
        self.timer.pack(side="left")

    def _done_view(self, name):
        ctk, c = self.ctk, self.card
        self._clear()
        ctk.CTkLabel(c, text="Jarvis", anchor="w", text_color=style.MUTED,
                     font=style.font(ctk, style.HINT_SIZE)).pack(fill="x", padx=18, pady=(14, 0))
        ctk.CTkLabel(c, text=f"Linked with {name}", anchor="w", font=style.font(ctk, 18, bold=True)
                     ).pack(fill="x", padx=18, pady=(2, 4))
        self.timer = None
        ctk.CTkLabel(c, text="For now it may see if this PC is on and speak messages here. You can change that, "
                             "or give it a name to say, under Settings > Linked PCs.", anchor="w",
                     justify="left", wraplength=380, text_color=style.MUTED).pack(fill="x", padx=18)
        bar = ctk.CTkFrame(c, fg_color="transparent")
        bar.pack(fill="x", padx=18, pady=(14, 16))
        ctk.CTkButton(bar, text="Done", width=90, command=self.close).pack(side="right")
        if self.open_settings:
            ctk.CTkButton(bar, text="Choose what it may do", width=180, **style.SECONDARY,
                          command=self._to_settings).pack(side="right", padx=8)

    def _place(self):
        """Centre on the screen."""
        try:
            self.win.update_idletasks()
            w, h = max(self.win.winfo_reqwidth(), 440), self.win.winfo_reqheight()
            x = (self.win.winfo_screenwidth() - w) // 2
            y = (self.win.winfo_screenheight() - h) // 3
            self.win.geometry(f"+{x}+{y}")
        except Exception:
            pass

    # ---- typing
    def code(self) -> str:
        return "".join(b.get().strip()[:1] for b in self.boxes)

    def _typed(self, i, event=None):
        if self.busy:
            return
        key = getattr(event, "keysym", "")
        if key in ("Tab", "ISO_Left_Tab", "Shift_L", "Shift_R", "Return"):
            return
        current = [b.get().strip()[:1] for b in self.boxes]
        if key == "BackSpace" and not self.boxes[i].get() and i > 0:
            self.boxes[i - 1].delete(0, "end")
            return self.boxes[i - 1].focus_set()
        new, nxt = spread_digits(self.boxes[i].get(), i, current)
        for b, v in zip(self.boxes, new):
            if b.get() != v:
                b.delete(0, "end")
                b.insert(0, v)
            b.configure(border_color=style.ACCENT if v else style.FIELD_BORDER)
        if new[i]:
            self.boxes[nxt].focus_set()
        if len(self.code()) == DIGITS and i == DIGITS - 1 and key not in ("BackSpace", "Delete"):
            self.link_now()

    def set_name(self, name):
        """The same PC asked again (for example it cancelled and clicked Link again): start over."""
        self.name = name
        if self.busy:
            return
        self._ask_view()
        self.show()

    def show(self):
        try:
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
        except Exception:
            pass

    # ---- buttons
    def link_now(self):
        if self.busy:
            return
        code = self.code()
        if len(code) != DIGITS:
            return self.status.configure(text="Type all 6 digits shown on the other PC.", text_color=style.WARNING)
        self.busy = True
        self.link_button.configure(state="disabled")
        self.status.configure(text="Linking...", text_color=style.MUTED)

        def work():
            try:
                self.result = (True, self.link.accept_request(code))
            except LinkError as e:
                self.result = (False, str(e))
            except Exception:
                log.exception("linking from the popup failed")
                self.result = (False, "Linking went wrong. Details are in the log.")
        threading.Thread(target=work, name="link-accept", daemon=True).start()

    def not_now(self):
        if not self.busy:
            self.link.decline_request()
        self.close()

    def _to_settings(self):
        self.close()
        try:
            self.open_settings("Linked PCs")
        except Exception:
            log.exception("could not open Linked PCs")

    def close(self):
        self.busy = False
        try:
            self.win.destroy()
        except Exception:
            pass

    def alive(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except Exception:
            return False

    # ---- background attempt and countdown (Tk is only touched on its own thread)
    def _tick(self):
        if not self.alive():
            return
        if self.result is not None:
            ok, text = self.result
            self.result, self.busy = None, False
            if ok:
                self._done_view(text)
            else:
                self.link_button.configure(state="normal")
                self.status.configure(text=text, text_color=style.WARNING)
                for b in self.boxes:
                    b.delete(0, "end")
                self.boxes[0].focus_set()
                if self.link.incoming_request() is None:          # the request is over: nothing to retry
                    self.link_button.configure(state="disabled")
        elif not self.busy and self.timer is not None:
            req = self.link.incoming_request()
            if req is None:
                self.timer.configure(text="This request ran out.")
                self.link_button.configure(state="disabled")
            else:
                m, s = divmod(req["seconds_left"], 60)
                self.timer.configure(text=f"Ends in {m}:{s:02d}")
        self.win.after(POLL_MS * 4, self._tick)


def show(ctk, parent, name, current=None, **kw):
    """Show the popup, or bring back the one already open. Returns the popup."""
    if current is not None and current.alive():
        current.set_name(name)
        return current
    return LinkRequestPopup(ctk, parent, name, **kw)
