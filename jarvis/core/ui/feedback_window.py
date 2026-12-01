"""The "Send feedback" window (settings bar and tray menu).

The user picks a type, writes what happened, and can include the last lines of the log, which are
shown (already cleaned) in an editable box so they can read or delete them first. "Open on GitHub"
opens a filled-in issue in the browser, where the user presses Submit. "Copy" puts the same text on
the clipboard for people without a GitHub account. Jarvis itself never sends anything.
"""
import logging
import webbrowser

from .. import feedback

log = logging.getLogger(__name__)

KIND_LABELS = {"Bug (something went wrong)": "bug", "Idea (something new or better)": "idea", "Other": "other"}
PUBLIC_NOTE = ("Feedback goes to the Jarvis page on GitHub, where anyone can read it. You press Submit there, "
               "Jarvis doesn't send anything by itself. Keys, emails and your Windows user name are hidden "
               "from the log, but read it before sending. No GitHub account? Click Copy and send it to the owner.")


class FeedbackWindow:
    def __init__(self, ctk, parent, *, open_url=None, log_text=None):
        self.ctk = ctk
        self.open_url = open_url or webbrowser.open
        self.info = feedback.system_info()
        self._log = feedback.log_tail() if log_text is None else log_text
        top = self.win = ctk.CTkToplevel(parent)
        top.title("Send feedback")
        top.geometry("620x620")
        top.minsize(480, 480)

        ctk.CTkLabel(top, text="Send feedback", font=ctk.CTkFont(size=18, weight="bold"),
                     anchor="w").pack(fill="x", padx=14, pady=(12, 2))
        ctk.CTkLabel(top, text=PUBLIC_NOTE, wraplength=580, justify="left", anchor="w",
                     text_color=("gray30", "gray70")).pack(fill="x", padx=14, pady=(0, 8))

        row = ctk.CTkFrame(top, fg_color="transparent")
        row.pack(fill="x", padx=14)
        ctk.CTkLabel(row, text="Type").pack(side="left", padx=(0, 8))
        self.kind = ctk.CTkOptionMenu(row, values=list(KIND_LABELS), width=260)
        self.kind.set(next(iter(KIND_LABELS)))
        self.kind.pack(side="left")

        ctk.CTkLabel(top, text="What happened, or what would you like?", anchor="w").pack(fill="x", padx=14,
                                                                                         pady=(10, 2))
        self.text = ctk.CTkTextbox(top, height=150, wrap="word")
        self.text.pack(fill="both", expand=True, padx=14)

        self.include = ctk.BooleanVar(value=bool(self._log))
        cb = ctk.CTkCheckBox(top, text="Include the last lines of the log (helps with bugs)",
                             variable=self.include, command=self._toggle_log)
        cb.pack(anchor="w", padx=14, pady=(10, 2))
        if not self._log:
            cb.configure(state="disabled", text="Include the last lines of the log (no log yet)")
        self.log_box = ctk.CTkTextbox(top, height=150, wrap="none", font=ctk.CTkFont(family="Consolas", size=11))
        self.log_box.insert("1.0", self._log)
        self.log_box.pack(fill="both", expand=True, padx=14)
        self._toggle_log()

        ctk.CTkLabel(top, text=self.info, anchor="w", text_color="gray55").pack(fill="x", padx=14, pady=(6, 0))
        bar = ctk.CTkFrame(top, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=10)
        self.status = ctk.CTkLabel(bar, text="", anchor="w")
        self.status.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(bar, text="Close", width=80, fg_color="gray40", command=top.destroy).pack(side="right", padx=4)
        ctk.CTkButton(bar, text="Copy", width=80, fg_color="gray40", command=self.copy).pack(side="right", padx=4)
        ctk.CTkButton(bar, text="Open on GitHub", width=140, command=self.send).pack(side="right", padx=4)
        try:
            top.transient(parent)
            top.lift()
            top.focus_force()
            self.text.focus_set()
        except Exception:
            pass

    # ---- form
    def _toggle_log(self):
        self.log_box.configure(state="normal" if self.include.get() else "disabled",
                               text_color=("gray10", "gray90") if self.include.get() else "gray50")

    def values(self):
        """(kind, text, log_text) as the user left them. The log is cleaned again in case it was edited."""
        kind = KIND_LABELS.get(self.kind.get(), "other")
        text = self.text.get("1.0", "end").strip()
        log_text = feedback.clean(self.log_box.get("1.0", "end").strip()) if self.include.get() else ""
        return kind, feedback.clean(text), log_text

    # ---- buttons
    def send(self):
        kind, text, log_text = self.values()
        if not text:
            return self.status.configure(text="Write a few words first.")
        try:
            self.open_url(feedback.issue_url(kind, text, self.info, log_text))
            self.status.configure(text="Opened in your browser. Check it and press Submit there.")
        except Exception:
            log.exception("could not open the feedback page")
            self.status.configure(text="Couldn't open the browser. Click Copy and send it instead.")

    def copy(self):
        kind, text, log_text = self.values()
        if not text:
            return self.status.configure(text="Write a few words first.")
        try:
            self.win.clipboard_clear()
            self.win.clipboard_append(feedback.as_text(kind, text, self.info, log_text))
            self.status.configure(text="Copied. Paste it in a message to the Jarvis owner.")
        except Exception:
            log.exception("could not copy feedback")
            self.status.configure(text="Couldn't copy. Details are in the log.")


def open_window(ctk, parent, **kw):
    return FeedbackWindow(ctk, parent, **kw)
