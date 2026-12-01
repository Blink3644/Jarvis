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


def open_window(ctk, parent, path=None):
    """A read-only window showing the list. Returns the window (None if the file can't be read)."""
    from . import style
    text = load(path)
    top = ctk.CTkToplevel(parent)
    top.title("Tests to run on a real PC")
    top.geometry("780x640")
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
