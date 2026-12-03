"""The "?" list of tests to run on a real PC (MANUAL_TESTS.md in the Jarvis folder).

The file is plain Markdown so it reads well on GitHub too; to_display() turns it into lines for the window.
"""
import logging
import re
from pathlib import Path

log = logging.getLogger(__name__)

PATH = Path(__file__).resolve().parents[3] / "MANUAL_TESTS.md"

_VERSION = re.compile(r"^For version:\s*(\S+)\s*$", re.M)
_STEP = re.compile(r"^(\d+)\.\s+(.*)$")


def load(path=None) -> str | None:
    """The file's text, or None if it is missing or unreadable."""
    try:
        return Path(path or PATH).read_text(encoding="utf-8")
    except OSError:
        log.exception("could not read the manual test list")
        return None


def file_version(text: str) -> str | None:
    """The version from the "For version: X" line."""
    m = _VERSION.search(text or "")
    return m.group(1) if m else None


def to_display(text: str) -> list[tuple[str, str]]:
    """Markdown -> (kind, text) lines. kind: title, heading, step, bullet, text or blank."""
    out = []
    for raw in (text or "").splitlines():
        line = raw.strip().replace("**", "").replace("`", "")
        if not line:
            if out and out[-1][0] != "blank":
                out.append(("blank", ""))
        elif line.startswith("## "):
            out.append(("heading", line[3:].strip()))
        elif line.startswith("# "):
            out.append(("title", line[2:].strip()))
        elif line.startswith("- "):
            out.append(("bullet", "• " + line[2:].strip()))
        elif _STEP.match(line):
            n, rest = _STEP.match(line).groups()
            out.append(("step", f"{n}. {rest}"))
        else:
            out.append(("text", line))
    return out


def tests_count(text: str) -> int:
    return sum(1 for kind, _ in to_display(text) if kind == "heading")


GOOD = ("#13865e", "#3cebaa")            # same green the guides use for "on" / "works"
ICONS = {"ok": "\u2713", "problem": "!", "skip": "\u2013", "running": "\u2026"}


class SelfCheckPanel:
    """The "Run self-check" box at the top of the test list (see jarvis/core/selfcheck.py).

    env_fn() -> selfcheck.Env with the running Jarvis's settings and voice (None: use the saved settings).
    The checks run in a worker thread; the Screens pictures run in small steps on the Tk thread."""

    def __init__(self, ctk, top, env_fn=None):
        from . import style
        self.ctk, self.top, self.env_fn = ctk, top, env_fn
        self.results, self.rows, self.running = [], {}, False
        card = ctk.CTkFrame(top, fg_color=style.CARD_BG, corner_radius=style.RADIUS + 2)
        card.pack(fill="x", padx=12, pady=(12, 0))
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(12, 4))
        text = ctk.CTkFrame(head, fg_color="transparent")
        text.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(text, text="SELF-CHECK", anchor="w", text_color=style.ACCENT_TEXT,
                     font=style.font(ctk, style.SECTION_SIZE, bold=True)).pack(fill="x")
        ctk.CTkLabel(text, text="Jarvis checks itself first, so the tests below are shorter.", anchor="w",
                     font=style.font(ctk, 15, bold=True)).pack(fill="x")
        ctk.CTkLabel(text, anchor="w", justify="left", wraplength=560, text_color=style.MUTED,
                     font=style.font(ctk, style.HINT_SIZE),
                     text=("Keys, sign-ins, voices, wake word, mic and every screen. About 2 minutes; windows "
                           "flash while it draws the screens, so don't click until it's done. It changes nothing, "
                           "sends nothing and uses no AI requests. Runs on any PC, no graphics card needed.")
                     ).pack(fill="x")
        self.run_btn = ctk.CTkButton(head, text="Run self-check", width=150, height=36,
                                     font=style.font(ctk, bold=True), command=self.start)
        self.run_btn.pack(side="right", padx=(12, 0), anchor="n")
        # results scroll inside a fixed height, so the test list below keeps most of the window
        self.list = ctk.CTkScrollableFrame(card, height=230, fg_color=style.INNER_BG, corner_radius=style.RADIUS)
        foot = ctk.CTkFrame(card, fg_color="transparent")
        self.foot = foot
        self.summary = ctk.CTkLabel(foot, text="", anchor="w", font=style.font(ctk, 13))
        self.summary.pack(side="left", fill="x", expand=True)
        self.copy_btn = ctk.CTkButton(foot, text="Copy results", width=120, height=30, command=self.copy,
                                      **style.SECONDARY)
        self.copy_btn.pack(side="right")
        self.pics_btn = ctk.CTkButton(foot, text="See pictures", width=120, height=30, command=self.pictures,
                                      **style.SECONDARY)
        self.pics_btn.pack(side="right", padx=(0, 8))
        ctk.CTkFrame(card, height=8, fg_color="transparent").pack(side="bottom")

    # ---- rows
    def _row(self, area):
        from . import style
        ctk = self.ctk
        row = ctk.CTkFrame(self.list, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=2)
        circle = ctk.CTkFrame(row, width=20, height=20, corner_radius=10, fg_color=style.MUTED)
        circle.pack(side="left", padx=(0, 10))
        circle.pack_propagate(False)
        dot = ctk.CTkLabel(circle, text=ICONS["running"], width=14, height=14, fg_color="transparent",
                           text_color=style.CARD_BG, font=style.font(ctk, 12, bold=True))
        dot.place(relx=0.5, rely=0.5, anchor="center")
        dot.circle = circle
        ctk.CTkLabel(row, text=area, width=150, anchor="w", font=style.font(ctk, 13, bold=True)).pack(side="left")
        detail = ctk.CTkLabel(row, text="Checking...", anchor="w", justify="left", wraplength=520,
                              text_color=style.MUTED)
        detail.pack(side="left", fill="x", expand=True)
        self.rows[area] = (dot, detail)
        return dot, detail

    def show(self, res):
        from . import style
        dot, detail = self.rows.get(res.area) or self._row(res.area)
        colour = {"ok": GOOD, "problem": style.WARNING}.get(res.status, style.MUTED)
        dot.configure(text=ICONS.get(res.status, "?"))
        dot.circle.configure(fg_color=colour)
        detail.configure(text=res.detail, text_color=style.TEXT if res.status != "skip" else style.MUTED)

    # ---- actions
    def start(self):
        if self.running:
            return
        from jarvis.core import config, selfcheck
        self.running, self.results = True, []
        for child in self.list.winfo_children():
            child.destroy()
        self.rows = {}
        self.list.pack(fill="x", padx=16, pady=(8, 4))
        self.foot.pack(fill="x", padx=16, pady=(4, 0))
        self.run_btn.configure(state="disabled", text="Checking...")
        self.summary.configure(text="Checking, about 2 minutes...")
        try:
            env = self.env_fn() if self.env_fn else None
        except Exception:
            log.exception("self-check: no environment from the app")
            env = None
        env = env or selfcheck.Env(config.load())

        def later(fn, *a):
            try:
                self.top.after(0, fn, *a)
            except Exception:                      # the window was closed meanwhile
                pass

        def work():
            selfcheck.run(env, on_result=lambda r: later(self._got, r))
            later(self._screens, env.cfg)
        import threading
        threading.Thread(target=work, name="self-check", daemon=True).start()

    def _got(self, res):
        self.results.append(res)
        try:
            self.show(res)
        except Exception:
            log.exception("self-check: could not show a result")

    def _screens(self, cfg):
        from jarvis.core.selfcheck import Result
        from . import screens_check
        self.show(Result("Screens", "running", "Drawing every Settings page and pop-up look..."))

        def done(res):
            if not self.top.winfo_exists():
                return
            self._got(res)
            self._finish()
        try:
            screens_check.start(self.top._root(), cfg, done)
        except Exception:
            log.exception("self-check: screens failed to start")
            done(Result("Screens", "problem", "Couldn't draw the screens. Details are in the log."))

    def _finish(self):
        from jarvis.core import selfcheck
        self.running = False
        self.run_btn.configure(state="normal", text="Run again")
        self.summary.configure(text=selfcheck.summary(self.results))
        try:
            self.top.lift()
        except Exception:
            pass

    def copy(self):
        from jarvis.core import selfcheck
        if not self.results:
            return
        self.top.clipboard_clear()
        self.top.clipboard_append(selfcheck.report(self.results))
        self.summary.configure(text=selfcheck.summary(self.results) + "  (copied)")

    def pictures(self):
        from . import screens_check
        try:
            screens_check.open_folder()
        except Exception:
            log.exception("could not open the pictures folder")


def open_window(ctk, parent, path=None, env_fn=None):
    """A read-only window showing the list, with the self-check on top. Returns the window
    (None if the file can't be read). env_fn: see SelfCheckPanel."""
    from . import style
    text = load(path)
    top = ctk.CTkToplevel(parent)
    top.title("Tests to run on a real PC")
    top.geometry("820x820")
    top.self_check = SelfCheckPanel(ctk, top, env_fn)
    box = ctk.CTkTextbox(top, wrap="word", fg_color=style.CARD_BG, border_width=0, corner_radius=10)
    box.pack(fill="both", expand=True, padx=12, pady=(12, 0))
    tb = box._textbox                       # the plain Tk Text underneath, for bold/indent tags
    mode = 1 if ctk.get_appearance_mode() == "Dark" else 0
    tb.configure(padx=14, pady=10, spacing1=1, spacing3=1)
    tb.tag_configure("title", font=("Segoe UI", 18, "bold"), foreground=style.ACCENT_TEXT[mode], spacing3=8)
    # Each test's heading is a full-width band, so the tests read as separate blocks.
    tb.tag_configure("heading", font=("Segoe UI", 13, "bold"), background=style.INNER_BG[mode],
                     lmargin1=8, lmargin2=8, spacing1=16, spacing3=6)
    tb.tag_configure("subtle", foreground=style.MUTED[mode])
    tb.tag_configure("step", lmargin1=12, lmargin2=30, spacing3=4)
    tb.tag_configure("bullet", lmargin1=12, lmargin2=24, spacing3=2)
    if text is None:
        box.insert("end", "The test list (MANUAL_TESTS.md) is missing from the Jarvis folder.\n")
    else:
        for kind, line in to_display(text):
            if kind == "text" and line.startswith(("Added:", "For version:")):
                kind = "subtle"
            box.insert("end", line + "\n", None if kind in ("text", "blank") else kind)
    box.configure(state="disabled")
    ctk.CTkButton(top, text="Close", width=96, height=32, command=top.destroy).pack(side="right", padx=12, pady=12)
    try:
        top.transient(parent)
        top.lift()
        top.focus_force()
    except Exception:
        pass
    return top
