"""The "?" list of tests to run on a real PC (MANUAL_TESTS.md in the Jarvis folder).

The file is plain Markdown so it reads well on GitHub too; to_display() turns it into lines for the window.
"""
import logging
import re
from dataclasses import dataclass, field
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


@dataclass
class Step:
    n: int
    do: str                      # what to do
    expect: str                  # what should happen ("" if the step has no "Expected:")
    extra: bool = False          # "Extra:" steps sit in a drop-down


@dataclass
class Test:
    number: int
    title: str
    time: str = ""               # "about 10 minutes"
    info: list = field(default_factory=list)      # "More info" lines: what you need, hardware, why
    steps: list = field(default_factory=list)

    @property
    def name(self) -> str:
        return f"{self.number}. {self.title}"


_HEAD = re.compile(r"^(\d+)\.\s+(.*)$")


def split_step(n: int, text: str) -> Step:
    extra = text.startswith("Extra:")
    if extra:
        text = text[len("Extra:"):].strip()
        text = text[:1].upper() + text[1:]
    do, sep, expect = text.partition("Expected:")
    return Step(n, do.strip(), expect.strip() if sep else "", extra)


def parse_tests(text: str) -> list:
    """MANUAL_TESTS.md -> [Test]. Under each "## N. Title": "Added:" is dropped, "Time:" is the time,
    numbered lines are steps and every other line goes into More info."""
    tests, cur = [], None
    for raw in (text or "").splitlines():
        line = raw.strip().replace("**", "").replace("`", "")
        if line.startswith("## "):
            m = _HEAD.match(line[3:].strip())
            cur = Test(int(m.group(1)), m.group(2).strip()) if m else Test(len(tests) + 1, line[3:].strip())
            tests.append(cur)
        elif cur is None or not line or line.startswith("Added:"):
            continue
        elif line.startswith("Time:"):
            cur.time = line[5:].strip()
        elif _STEP.match(line):
            n, rest = _STEP.match(line).groups()
            cur.steps.append(split_step(int(n), rest))
        else:
            cur.info.append(line.lstrip("- "))
    return tests


def short_time(time: str) -> str:
    """'about 10 minutes' -> '10 min', 'about an hour' -> '1 hour'."""
    t = time.lower().replace("about ", "")
    m = re.match(r"(\d+)\s*minutes?(.*)", t)
    if m:
        return f"{m.group(1)} min"
    return "1 hour" if "hour" in t else t


GOOD = ("#13865e", "#3cebaa")            # same green the guides use for "on" / "works"
BAD = ("#c0392b", "#ff6b6b")
ICONS = {"ok": "\u2713", "problem": "!", "skip": "\u2013", "running": "\u2026"}
OPEN, CLOSED = "\u25be", "\u25b8"        # drop-down arrows
WRAP = 600

CHECKS_TEXT = ("It checks your AI keys, Calendar, ClickUp, Spotify, OBS and linked PCs (only reading, never "
               "changing), says a test sentence to itself to check the wake word and speech-to-text, checks "
               "the voices, mic and speaker, your saved notes, routines and scares, and takes a picture of every "
               "Settings page in every theme and of every pop-up look (\"See pictures\"). Settings windows "
               "flash past while it does that, so don't click until it's done. It uses no AI requests and "
               "sends nothing. Runs on any PC, no graphics card needed.")


def _style():
    from . import style
    return style


def _clickable(widgets, fn):
    for w in widgets:
        try:
            w.bind("<Button-1>", lambda _e: fn())
            w.configure(cursor="hand2")
        except Exception:
            pass


class Fold:
    """A drop-down: a small "\u25b8 Title" line; clicking it shows or hides what's under it."""

    def __init__(self, ctk, parent, title, text=None, is_open=False, size=12, padx=0):
        style = _style()
        self.title, self.is_open = title, is_open
        self.frame = ctk.CTkFrame(parent, fg_color="transparent")
        self.head = ctk.CTkLabel(self.frame, text="", anchor="w", text_color=style.MUTED,
                                 font=style.font(ctk, size))
        self.head.pack(anchor="w", padx=padx)
        _clickable([self.head], self.toggle)
        self.body = ctk.CTkFrame(self.frame, fg_color="transparent")
        if text:
            ctk.CTkLabel(self.body, text=text, anchor="w", justify="left", wraplength=WRAP - 20,
                         text_color=style.MUTED, font=style.font(ctk, style.HINT_SIZE)).pack(
                             fill="x", padx=(padx + 16, 0), pady=(0, 4))
        self._draw()

    def _draw(self):
        self.head.configure(text=f"{OPEN if self.is_open else CLOSED}  {self.title}")
        if self.is_open:
            self.body.pack(fill="x")
        else:
            self.body.pack_forget()

    def toggle(self):
        self.is_open = not self.is_open
        self._draw()


def _circle(ctk, parent, status):
    style = _style()
    colour = {"ok": GOOD, "problem": style.WARNING}.get(status, style.MUTED)
    c = ctk.CTkFrame(parent, width=20, height=20, corner_radius=10, fg_color=colour)
    c.pack_propagate(False)
    ctk.CTkLabel(c, text=ICONS.get(status, "?"), width=14, height=14, fg_color="transparent",
                 text_color=style.CARD_BG, font=style.font(ctk, 12, bold=True)).place(
                     relx=0.5, rely=0.5, anchor="center")
    return c


class ResultRow:
    """icon | area | a few words | arrow. Click to show the full story under it."""

    def __init__(self, ctk, parent, status, area, headline, detail, fix="", is_open=False):
        style = _style()
        self.frame = ctk.CTkFrame(parent, fg_color="transparent")
        self.frame.pack(fill="x", padx=12, pady=3)
        head = ctk.CTkFrame(self.frame, fg_color="transparent")
        head.pack(fill="x")
        _circle(ctk, head, status).pack(side="left", padx=(0, 10))
        a = ctk.CTkLabel(head, text=area, width=150, anchor="w", font=style.font(ctk, 14, bold=True),
                         text_color=style.MUTED if status == "skip" else style.TEXT)
        a.pack(side="left")
        h = ctk.CTkLabel(head, text=headline, anchor="w", justify="left", wraplength=420,
                         text_color=style.MUTED if status == "skip" else style.TEXT, font=style.font(ctk, 14))
        h.pack(side="left", fill="x", expand=True)
        self.arrow = ctk.CTkLabel(head, text="", width=20, text_color=style.MUTED)
        self.arrow.pack(side="right")
        if fix:
            ctk.CTkLabel(self.frame, text=f"Fix: {fix}", anchor="w", justify="left", wraplength=WRAP - 40,
                         font=style.font(ctk, 13)).pack(fill="x", padx=(180, 0), pady=(2, 0))
        self.body = ctk.CTkLabel(self.frame, text=detail, anchor="w", justify="left", wraplength=WRAP - 40,
                                 text_color=style.MUTED, font=style.font(ctk, style.HINT_SIZE))
        self.is_open = is_open
        _clickable([head, a, h, self.arrow], self.toggle)
        self._draw()

    def _draw(self):
        self.arrow.configure(text=OPEN if self.is_open else CLOSED)
        if self.is_open:
            self.body.pack(fill="x", padx=(180, 0), pady=(2, 2))
        else:
            self.body.pack_forget()

    def toggle(self):
        self.is_open = not self.is_open
        self._draw()


class SelfCheckPanel:
    """The "Run self-check" box at the top of the Tests window (see jarvis/core/selfcheck.py).

    One line says how it went; problems show what to do; everything else is one short line each, with
    the full story in a drop-down. env_fn() -> selfcheck.Env with the running Jarvis's settings and voice
    (None: use the saved settings). The checks run in a worker thread; the Screens pictures run in small
    steps on the Tk thread."""

    def __init__(self, ctk, parent, top, env_fn=None):
        style = _style()
        self.ctk, self.top, self.env_fn = ctk, top, env_fn
        self.results, self.running = [], False
        card = ctk.CTkFrame(parent, fg_color=style.CARD_BG, corner_radius=style.RADIUS + 2)
        card.pack(fill="x", padx=4, pady=(4, 0))
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(12, 4))
        text = ctk.CTkFrame(head, fg_color="transparent")
        text.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(text, text="SELF-CHECK", anchor="w", text_color=style.ACCENT_TEXT,
                     font=style.font(ctk, style.SECTION_SIZE, bold=True)).pack(fill="x")
        ctk.CTkLabel(text, text="Jarvis checks itself. About 2 minutes. Changes nothing.", anchor="w",
                     font=style.font(ctk, 15, bold=True)).pack(fill="x")
        Fold(ctk, text, "What does it check?", CHECKS_TEXT).frame.pack(fill="x", pady=(2, 0))
        self.run_btn = ctk.CTkButton(head, text="Run self-check", width=150, height=36,
                                     font=style.font(ctk, bold=True), command=self.start)
        self.run_btn.pack(side="right", padx=(12, 0), anchor="n")
        self.banner = ctk.CTkFrame(card, fg_color=style.INNER_BG, corner_radius=style.RADIUS)
        self.box = ctk.CTkFrame(card, fg_color="transparent")
        self.foot = ctk.CTkFrame(card, fg_color="transparent")
        ctk.CTkButton(self.foot, text="Copy results", width=120, height=30, command=self.copy,
                      **style.SECONDARY).pack(side="right")
        ctk.CTkButton(self.foot, text="See pictures", width=120, height=30, command=self.pictures,
                      **style.SECONDARY).pack(side="right", padx=(0, 8))
        self.copied = ctk.CTkLabel(self.foot, text="", anchor="w", text_color=style.MUTED)
        self.copied.pack(side="left")
        self.bottom = ctk.CTkFrame(card, height=10, fg_color="transparent")
        self.bottom.pack(side="bottom")

    # ---- the one line at the top
    def _banner(self, status, big, small=""):
        style = _style()
        for c in self.banner.winfo_children():
            c.destroy()
        row = ctk_row = self.ctk.CTkFrame(self.banner, fg_color="transparent")
        ctk_row.pack(fill="x", padx=14, pady=10)
        _circle(self.ctk, row, status).pack(side="left", padx=(0, 10))
        colour = {"ok": GOOD, "problem": style.WARNING}.get(status, style.TEXT)
        self.ctk.CTkLabel(row, text=big, anchor="w", text_color=colour,
                          font=style.font(self.ctk, 17, bold=True)).pack(side="left")
        self.ctk.CTkLabel(row, text=small, anchor="e", text_color=style.MUTED).pack(side="right")
        self.banner.pack(fill="x", padx=16, pady=(8, 4), before=self.bottom)

    def show_results(self):
        """Problems first (with what to do), then one line per working check, then what isn't set up."""
        from jarvis.core.selfcheck import OK, PROBLEM, SKIP
        style = _style()
        ctk = self.ctk
        for c in self.box.winfo_children():
            c.destroy()
        rs = self.results
        bad = [r for r in rs if r.status == PROBLEM]
        good = [r for r in rs if r.status == OK]
        skip = [r for r in rs if r.status == SKIP]
        small = "  \u00b7  ".join(x for x in (f"{len(good)} working" if bad else "",
                                              f"{len(skip)} not set up" if skip else "") if x)
        if bad:
            self._banner("problem", f"{len(bad)} thing{'s' * (len(bad) != 1)} need{'s' * (len(bad) == 1)} a look",
                         small)
        else:
            self._banner("ok", "All good", f"{len(good)} working" + (f"  \u00b7  {small}" if small else ""))
        for r in bad:
            g = ctk.CTkFrame(self.box, fg_color=style.INNER_BG, corner_radius=style.RADIUS)
            g.pack(fill="x", pady=(0, 6))
            ResultRow(ctk, g, PROBLEM, r.area, r.headline, r.detail, fix=r.fix).frame.pack_configure(pady=8)
        if good:
            g = ctk.CTkFrame(self.box, fg_color=style.INNER_BG, corner_radius=style.RADIUS)
            g.pack(fill="x", pady=(0, 6))
            ctk.CTkFrame(g, height=4, fg_color="transparent").pack()
            for r in good:
                ResultRow(ctk, g, OK, r.area, r.headline, r.detail)
            ctk.CTkFrame(g, height=4, fg_color="transparent").pack()
        if skip:
            g = ctk.CTkFrame(self.box, fg_color=style.INNER_BG, corner_radius=style.RADIUS)
            g.pack(fill="x", pady=(0, 6))
            ResultRow(ctk, g, SKIP, "Not set up", ", ".join(r.area for r in skip),
                      "\n".join(f"{r.area}: {r.detail}" for r in skip)).frame.pack_configure(pady=8)
        self.box.pack(fill="x", padx=16, pady=(4, 0), before=self.bottom)
        self.foot.pack(fill="x", padx=16, pady=(4, 0), before=self.bottom)

    # ---- actions
    def start(self):
        if self.running:
            return
        from jarvis.core import config, selfcheck
        self.running, self.results = True, []
        self.box.pack_forget()
        self.foot.pack_forget()
        self.run_btn.configure(state="disabled", text="Checking...")
        self._banner("running", "Checking...", "about 2 minutes")
        try:
            env = self.env_fn() if self.env_fn else None
        except Exception:
            log.exception("self-check: no environment from the app")
            env = None
        env = env or selfcheck.Env(config.load())
        total = len(selfcheck.CHECKS) + 1

        def later(fn, *a):
            try:
                self.top.after(0, fn, *a)
            except Exception:                      # the window was closed meanwhile
                pass

        def got(r):
            self.results.append(r)
            self._banner("running", "Checking...", f"{len(self.results)} of {total} done")

        def work():
            selfcheck.run(env, on_result=lambda r: later(got, r))
            later(self._screens, env.cfg)
        import threading
        threading.Thread(target=work, name="self-check", daemon=True).start()

    def _screens(self, cfg):
        from jarvis.core.selfcheck import PROBLEM, Result
        from . import screens_check
        self._banner("running", "Taking pictures of every screen...", "don't click for a minute")

        def done(res):
            try:
                if not self.top.winfo_exists():
                    return
            except Exception:
                return
            self.results.append(res)
            self._finish()
        try:
            screens_check.start(self.top._root(), cfg, done)
        except Exception:
            log.exception("self-check: screens failed to start")
            done(Result("Screens", PROBLEM, "Couldn't draw the screens. Details are in the log.",
                        short="The check crashed", fix="Send your results to the owner."))

    def _finish(self):
        from jarvis.core import selfcheck
        self.running = False
        self.run_btn.configure(state="normal", text="Run again")
        log.info("self-check done: %s", selfcheck.summary(self.results))
        self.show_results()
        try:
            self.top.lift()
        except Exception:
            pass

    def report(self) -> str:
        from jarvis.core import selfcheck
        return selfcheck.report(self.results) if self.results else ""

    def copy(self):
        if not self.results:
            return
        self.top.clipboard_clear()
        self.top.clipboard_append(self.report())
        self.copied.configure(text="Copied.")

    def pictures(self):
        from . import screens_check
        try:
            screens_check.open_folder()
        except Exception:
            log.exception("could not open the pictures folder")


class TestCard:
    """One test: a drop-down with its steps, and Passed / Mixed / Failed buttons."""

    def __init__(self, ctk, parent, owner, test, is_open=False):
        style = _style()
        self.ctk, self.owner, self.test = ctk, owner, test
        self.frame = ctk.CTkFrame(parent, fg_color=style.INNER_BG, corner_radius=style.RADIUS)
        self.frame.pack(fill="x", pady=(0, 8))
        head = ctk.CTkFrame(self.frame, fg_color="transparent")
        head.pack(fill="x", padx=12, pady=8)
        self.arrow = ctk.CTkLabel(head, text="", width=18, text_color=style.TEXT)
        self.arrow.pack(side="left")
        title = ctk.CTkLabel(head, text=test.name, anchor="w", font=style.font(ctk, 15, bold=True))
        title.pack(side="left", padx=(4, 0))
        self.picks = ctk.CTkFrame(head, fg_color="transparent")
        self.picks.pack(side="right")
        mins = ctk.CTkLabel(head, text=short_time(test.time), text_color=style.MUTED)
        mins.pack(side="right", padx=10)
        _clickable([head, self.arrow, title, mins], self.toggle)
        self.body = ctk.CTkFrame(self.frame, fg_color="transparent")
        main = [s for s in test.steps if not s.extra]
        extra = [s for s in test.steps if s.extra]
        for st in main:
            self._step(self.body, st)
        if extra:
            f = Fold(ctk, self.body, f"More steps if you have time ({len(extra)})", padx=14)
            f.frame.pack(fill="x", pady=(2, 0))
            for st in extra:
                self._step(f.body, st)
        if test.info:
            Fold(ctk, self.body, "More info (what you need, hardware, why)", "\n".join(test.info),
                 padx=14).frame.pack(fill="x", pady=(2, 0))
        self.problem = None
        self.is_open = is_open
        self._draw_picks()
        self._draw()

    def _step(self, parent, st):
        style = _style()
        row = self.ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(2, 3))
        self.ctk.CTkLabel(row, text=f"{st.n}.", width=26, anchor="nw",
                          font=style.font(self.ctk, 13, bold=True)).pack(side="left", anchor="n")
        col = self.ctk.CTkFrame(row, fg_color="transparent")
        col.pack(side="left", fill="x", expand=True)
        self.ctk.CTkLabel(col, text=st.do, anchor="w", justify="left", wraplength=WRAP, height=20,
                          font=style.font(self.ctk, 13)).pack(fill="x")
        if st.expect:
            self.ctk.CTkLabel(col, text=f"Expect: {st.expect}", anchor="w", justify="left", wraplength=WRAP,
                              height=20, text_color=style.MUTED, font=style.font(self.ctk, 13)).pack(fill="x")

    def _draw(self):
        self.arrow.configure(text=OPEN if self.is_open else CLOSED)
        if self.is_open:
            self.body.pack(fill="x", pady=(0, 10))
        else:
            self.body.pack_forget()

    def toggle(self):
        self.is_open = not self.is_open
        self._draw()

    @property
    def entry(self):
        return self.owner.results.get(self.test.name)

    def _draw_picks(self):
        from jarvis.core import test_results as tr
        style = _style()
        ctk = self.ctk
        for c in self.picks.winfo_children():
            c.destroy()
        colours = {tr.PASSED: GOOD, tr.MIXED: style.WARNING, tr.FAILED: BAD}
        e = self.entry
        if e:                                      # the choice, filled in; click it to change it
            res = e["result"]
            mark = {tr.PASSED: "\u2713 ", tr.MIXED: "~ ", tr.FAILED: "\u2715 "}[res]
            b = ctk.CTkButton(self.picks, text=mark + tr.LABELS[res], width=100, height=26, corner_radius=13,
                              fg_color=colours[res], hover_color=colours[res], text_color=style.CARD_BG,
                              font=style.font(ctk, 12, bold=True), command=self._change)
            b.pack(side="left")
            ctk.CTkLabel(self.picks, text=e["date"][5:].replace("-", "/"), width=44,
                         text_color=style.MUTED).pack(side="left", padx=(8, 0))
            return
        for res in (tr.PASSED, tr.MIXED, tr.FAILED):
            ctk.CTkButton(self.picks, text=tr.LABELS[res], width=64, height=26, corner_radius=13,
                          fg_color="transparent", border_width=1, border_color=colours[res],
                          text_color=colours[res], hover_color=style.HOVER_BG, font=style.font(ctk, 12, bold=True),
                          command=lambda r=res: self.pick(r)).pack(side="left", padx=(6, 0))

    def _change(self):
        from jarvis.core import test_results as tr
        tr.clear(self.owner.version, self.owner.results, self.test.name)
        self._close_problem()
        self._draw_picks()
        self.owner.update_progress()

    def pick(self, result):
        from jarvis.core import test_results as tr
        tr.record(self.owner.version, self.owner.results, self.test.name, result)
        self._draw_picks()
        self.owner.update_progress()
        if result == tr.PASSED:
            self._close_problem()
            self.is_open = False
            self._draw()
            self.owner.open_next(self)
        else:
            self.is_open = True
            self._draw()
            self._open_problem()

    # ---- "What went wrong?"
    def _close_problem(self):
        if self.problem is not None:
            self.problem.destroy()
            self.problem = None

    def _open_problem(self):
        from jarvis.core import test_results as tr
        style = _style()
        ctk = self.ctk
        self._close_problem()
        box = ctk.CTkFrame(self.body, fg_color=style.CARD_BG, corner_radius=style.RADIUS,
                           border_width=1, border_color=style.WARNING)
        box.pack(fill="x", padx=14, pady=(8, 0))
        self.problem = box
        ctk.CTkLabel(box, text="What went wrong?", anchor="w", font=style.font(ctk, 14, bold=True)).pack(
            fill="x", padx=12, pady=(10, 4))
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=12)
        ctk.CTkLabel(row, text="Step", anchor="w").pack(side="left")
        steps = [f"Step {s.n}" for s in self.test.steps] + [tr.MORE_THAN_ONE]
        self.step_var = ctk.StringVar(value=(self.entry or {}).get("step") or steps[0])
        ctk.CTkOptionMenu(row, values=steps, variable=self.step_var, width=150).pack(side="left", padx=8)
        self.note = ctk.CTkTextbox(box, height=70, wrap="word")
        self.note.pack(fill="x", padx=12, pady=(8, 4))
        self.note.insert("1.0", (self.entry or {}).get("note", ""))
        self.include = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(box, text="Add my self-check results and the last log lines (no keys or passwords)",
                        variable=self.include).pack(anchor="w", padx=12, pady=(4, 0))
        btns = ctk.CTkFrame(box, fg_color="transparent")
        btns.pack(fill="x", padx=12, pady=10)
        self.sent = ctk.CTkLabel(btns, text="", anchor="w", text_color=style.MUTED)
        self.sent.pack(side="left")
        ctk.CTkButton(btns, text="Copy instead", width=120, **style.SECONDARY,
                      command=lambda: self.send(copy=True)).pack(side="right")
        ctk.CTkButton(btns, text="Send to the owner", width=150,
                      command=self.send).pack(side="right", padx=(0, 8))

    def send(self, copy=False):
        from jarvis.core import test_results as tr
        e = self.entry
        if not e:
            return
        note = self.note.get("1.0", "end").strip()
        tr.record(self.owner.version, self.owner.results, self.test.name, e["result"],
                  step=self.step_var.get(), note=note)
        self.owner.deliver(only=self.test.name, include=self.include.get(), copy=copy)
        self.sent.configure(text="Copied. Paste it to the owner." if copy else
                            "Opened in your browser: press Create there.")


class TestList:
    """The tests from MANUAL_TESTS.md as drop-down cards, each with Passed / Mixed / Failed."""

    def __init__(self, ctk, parent, text, panel, open_url=None):
        from jarvis.core import test_results as tr
        import webbrowser
        style = _style()
        self.ctk, self.panel = ctk, panel
        self.open_url = open_url or webbrowser.open
        self.version = file_version(text) or "?"
        self.tests = parse_tests(text)
        self.results = tr.load(self.version)
        card = ctk.CTkFrame(parent, fg_color=style.CARD_BG, corner_radius=style.RADIUS + 2)
        card.pack(fill="x", padx=4, pady=(12, 4))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=12)
        ctk.CTkLabel(inner, text="Tests to run", anchor="w", text_color=style.ACCENT_TEXT,
                     font=style.font(ctk, 20, bold=True)).pack(fill="x")
        ctk.CTkLabel(inner, text="Do them in order. When you finish one, tap how it went.", anchor="w",
                     text_color=style.MUTED).pack(fill="x", pady=(0, 8))
        first_open = next((t.name for t in self.tests if t.name not in self.results), None)
        self.cards = [TestCard(ctk, inner, self, t, is_open=t.name == first_open) for t in self.tests]
        foot = ctk.CTkFrame(inner, fg_color="transparent")
        foot.pack(fill="x", pady=(4, 0))
        self.progress = ctk.CTkLabel(foot, text="", anchor="w", font=style.font(ctk, 13, bold=True))
        self.progress.pack(side="left")
        ctk.CTkButton(foot, text="Copy all", width=90, **style.SECONDARY,
                      command=lambda: self.deliver(copy=True)).pack(side="right")
        ctk.CTkButton(foot, text="Send all my results", width=170,
                      command=self.deliver).pack(side="right", padx=(0, 8))
        self.status = ctk.CTkLabel(inner, text="", anchor="e", text_color=style.MUTED)
        self.status.pack(fill="x")
        self.update_progress()

    def update_progress(self):
        from jarvis.core import test_results as tr
        self.progress.configure(text=tr.progress_line(self.results, len(self.tests)))

    def open_next(self, card):
        i = self.cards.index(card)
        for c in self.cards[i + 1:]:
            if not c.entry:
                c.is_open = True
                c._draw()
                return

    def deliver(self, only=None, include=True, copy=False):
        """Send (a GitHub issue the user creates) or copy one test's result, or all of them."""
        from jarvis.core import test_results as tr
        if not only and not self.results:
            self.status.configure(text="Tap Passed, Mixed or Failed on a test first.")
            return
        text = tr.report(self.results, [t.name for t in self.tests], self.version, only=only,
                         self_check=self.panel.report() if include else "")
        top = self.progress.winfo_toplevel()
        if copy:
            top.clipboard_clear()
            top.clipboard_append(tr.copy_text(text, include))
        else:
            self.open_url(tr.issue_link(text, include))
        log.info("manual test results %s (%s)", "copied" if copy else "opened on GitHub", only or "all")
        if not only:
            self.status.configure(text="Copied. Paste it to the owner." if copy else
                                  "Opened in your browser: press Create there.")


def open_window(ctk, parent, path=None, env_fn=None, open_url=None):
    """The Tests window: the self-check on top, the tests below. Returns the window.
    env_fn: see SelfCheckPanel. open_url: for tests (default: the web browser)."""
    style = _style()
    text = load(path)
    top = ctk.CTkToplevel(parent)
    top.title("Tests to run on a real PC")
    top.geometry("860x860")
    bar = ctk.CTkFrame(top, fg_color="transparent")
    bar.pack(side="bottom", fill="x", padx=12, pady=(4, 12))
    ctk.CTkButton(bar, text="Close", width=96, height=32, command=top.destroy).pack(side="right")
    page = ctk.CTkScrollableFrame(top, fg_color="transparent")
    page.pack(fill="both", expand=True, padx=8, pady=(8, 0))
    top.self_check = SelfCheckPanel(ctk, page, top, env_fn)
    if text is None:
        ctk.CTkLabel(page, text="The test list (MANUAL_TESTS.md) is missing from the Jarvis folder.",
                     text_color=style.WARNING).pack(pady=20)
        top.test_list = None
    else:
        top.test_list = TestList(ctk, page, text, top.self_check, open_url)
    try:
        top.transient(parent)
        top.lift()
        top.focus_force()
    except Exception:
        pass
    return top
