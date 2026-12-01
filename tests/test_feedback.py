import urllib.parse
from pathlib import Path

import pytest

from jarvis.core import feedback

ROOT = Path(__file__).resolve().parents[1]


def _query(url):
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))


def test_clean_hides_keys_tokens_emails_and_user(monkeypatch):
    monkeypatch.setenv("USERNAME", "elmo")
    monkeypatch.setenv("USER", "elmo")
    raw = ("key AIza" + "x" * 30 + " openai sk-" + "a" * 30 + " gh ghp_" + "b" * 30 +
           " mail someone@example.com path C:\\Users\\elmo\\AppData\\Roaming\\Jarvis "
           "password=hunter2 Authorization: Bearer abcdefghijklmnopqrstu "
           "clickup pk_" + "1" * 30 + " ok")
    out = feedback.clean(raw)
    for bad in ("AIza", "sk-aaa", "ghp_", "someone@example.com", "elmo", "hunter2", "abcdefghijklmnop", "pk_111"):
        assert bad not in out, bad
    assert "C:\\Users\\[YOU]\\AppData" in out and out.endswith(" ok")


def test_log_tail(tmp_path):
    p = tmp_path / "jarvis.log"
    p.write_text("\n".join(f"line {i}" for i in range(100)) + "\nkey=SECRET123\n", encoding="utf-8")
    tail = feedback.log_tail(5, p)
    assert tail.splitlines()[0] == "line 96" and "SECRET123" not in tail
    assert feedback.log_tail(5, tmp_path / "missing.log") == ""


def test_issue_url_fields_match_the_form():
    url = feedback.issue_url("bug", "The wake word stopped working", "Jarvis 1 · Windows 11", "a\nb")
    assert url.startswith("https://github.com/Blink3644/Jarvis/issues/new?")
    q = _query(url)
    assert q["template"] == feedback.TEMPLATE
    assert q["title"] == "[Bug] The wake word stopped working"
    assert q["details"] == "The wake word stopped working" and q["system"] == "Jarvis 1 · Windows 11"
    assert q["log"] == "a\nb"
    form = (ROOT / ".github" / "ISSUE_TEMPLATE" / feedback.TEMPLATE).read_text(encoding="utf-8")
    for field in ("details", "system", "log"):
        assert f"id: {field}" in form            # GitHub fills a field only when the id matches
    assert 'labels: ["feedback"]' in form


def test_issue_url_without_log_and_long_inputs():
    assert "log" not in _query(feedback.issue_url("idea", "More voices", "v"))
    long_log = "\n".join(f"2026-12-01 INFO some.module: a fairly long log line number {i}" for i in range(400))
    url = feedback.issue_url("bug", "x " * 50, "v", long_log)
    assert len(url) <= feedback.MAX_URL
    kept = _query(url)["log"].splitlines()
    assert kept and kept[-1].endswith("number 399")          # newest lines kept
    url = feedback.issue_url("other", "word " * 3000, "v")
    assert len(url) <= feedback.MAX_URL and "cut, too long" in _query(url)["details"]


def test_title_and_text():
    assert feedback.title_for("idea", "") == "[Idea] Feedback"
    assert len(feedback.title_for("bug", "a" * 200)) < 80
    t = feedback.as_text("bug", "It broke", "Jarvis 1", "log line")
    assert t.startswith("[Bug] It broke") and "Jarvis 1" in t and "log line" in t
    assert "Last lines" not in feedback.as_text("bug", "It broke", "Jarvis 1", "")


def test_system_info_has_version_only():
    from jarvis import __version__
    info = feedback.system_info()
    assert f"Jarvis {__version__}" in info


def test_window_smoke():
    try:
        import customtkinter as ctk
        root = ctk.CTk()
        root.withdraw()
    except Exception as e:
        pytest.skip(f"Tk unavailable: {e}")
    from jarvis.core.ui import feedback_window
    opened = []
    try:
        w = feedback_window.open_window(ctk, root, open_url=opened.append, log_text="old line\nnew line")
        w.send()
        assert not opened                                 # nothing written yet
        w.text.insert("1.0", "Timers don't ring, my mail is me@example.com")
        w.send()
        q = _query(opened[0])
        assert "me@example.com" not in q["details"] and q["log"] == "old line\nnew line"
        w.include.set(False)
        w._toggle_log()
        w.send()
        assert "log" not in _query(opened[1])
        w.copy()
        assert root.clipboard_get().startswith("[Bug] Timers")
    finally:
        root.destroy()
