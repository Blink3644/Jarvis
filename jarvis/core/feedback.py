"""Send feedback: build a pre-filled GitHub issue for the owner's repo (Blink3644/Jarvis).

Jarvis never posts anything itself and holds no GitHub token. It only builds a link to GitHub's
"new issue" page (using the feedback form in .github/ISSUE_TEMPLATE/feedback.yml, which adds the
"feedback" label) and the user presses Submit there. For people without a GitHub account the same
text can be copied and sent to the owner another way.

What goes in: the type (bug / idea / other), the user's own words, the Jarvis and Windows versions,
and (only if the user ticks it, after seeing it) the last lines of jarvis.log. The log lines are
cleaned first: API keys, tokens, email addresses and the Windows user name are blanked out.
"""
import logging
import os
import platform
import re
import urllib.parse
from pathlib import Path

from . import logs, paths
from .updater import REPO

log = logging.getLogger(__name__)

TEMPLATE = "feedback.yml"
KINDS = {"bug": "Bug", "idea": "Idea", "other": "Other", "test": "Test result"}
LOG_LINES = 40
MAX_URL = 7500              # browsers and GitHub cope with ~8 KB links; stay under that

_SECRET_RE = re.compile(
    r"\bsk-[A-Za-z0-9_\-]{16,}"                 # OpenAI / Anthropic (sk-ant-...)
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}"
    r"|\bpk_[A-Za-z0-9_]{20,}"                  # ClickUp personal token
    r"|\b(?:Bearer|token)\s+[A-Za-z0-9._\-]{16,}"
    r"|\b(?:password|passwd|pwd|secret|token|api_key|apikey)\s*[=:]\s*\S+", re.I)
_EMAIL_RE = re.compile(r"[\w.+\-]+@[\w\-]+\.[\w.\-]+")
_USER_DIR_RE = re.compile(r"([A-Za-z]:[\\/]+Users[\\/]+)[^\\/\s'\"]+", re.I)


def clean(text: str) -> str:
    """Blank out keys, tokens, emails and the Windows user name in text that may be shared."""
    text = logs.redact(text or "")
    text = _SECRET_RE.sub("[HIDDEN]", text)
    text = _EMAIL_RE.sub("[EMAIL]", text)
    text = _USER_DIR_RE.sub(r"\1[YOU]", text)
    user = os.environ.get("USERNAME") or os.environ.get("USER")
    if user and len(user) >= 3:
        text = re.sub(re.escape(user), "[YOU]", text, flags=re.I)
    return text


def log_tail(n: int = LOG_LINES, path: Path | None = None) -> str:
    """The last n lines of jarvis.log, cleaned. Empty if there is no log yet."""
    path = path or paths.sub("logs") / "jarvis.log"
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return clean("\n".join(lines[-n:]))


def system_info() -> str:
    """One short line: Jarvis version and Windows version. Nothing personal."""
    from jarvis import __version__
    try:
        win = f"{platform.system()} {platform.release()} ({platform.version()})"
    except Exception:
        win = "unknown"
    return f"Jarvis {__version__} · {win} · Python {platform.python_version()}"


def title_for(kind: str, text: str) -> str:
    first = " ".join((text or "").split())
    if len(first) > 60:
        first = first[:57].rstrip() + "..."
    return f"[{KINDS.get(kind, 'Other')}] {first or 'Feedback'}"


def as_text(kind: str, text: str, info: str, log_text: str = "") -> str:
    """The whole feedback as plain text (for the Copy button)."""
    parts = [title_for(kind, text), "", (text or "").strip(), "", info]
    if log_text.strip():
        parts += ["", "Last lines of the log:", log_text.strip()]
    return "\n".join(parts).strip() + "\n"


def issue_url(kind: str, text: str, info: str, log_text: str = "") -> str:
    """A link to GitHub's new-issue page with the feedback form filled in.

    Field names match the ids in .github/ISSUE_TEMPLATE/feedback.yml. If the link would be too long,
    the log is shortened from the top (the newest lines are kept), then the user's text is cut.
    """
    def build(details, logs_):
        q = {"template": TEMPLATE, "title": title_for(kind, text),
             "details": details, "system": info}
        if logs_:
            q["log"] = logs_
        return f"https://github.com/{REPO}/issues/new?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)

    details = (text or "").strip()
    lines = [l for l in (log_text or "").strip().splitlines()]
    url = build(details, "\n".join(lines))
    while len(url) > MAX_URL and lines:
        lines = lines[max(1, len(lines) // 4):]
        url = build(details, "\n".join(lines))
    full, keep = details, len(details)
    while len(url) > MAX_URL and keep > 200:
        keep = int(keep * 0.8)
        details = full[:keep].rstrip() + " ... (cut, too long for a link: use Copy for the rest)"
        url = build(details, "")
    return url
