"""The "?" list of tests to run on a real PC (MANUAL_TESTS.md + jarvis/core/ui/manual_tests.py)."""
import fnmatch
from pathlib import Path

import pytest

import jarvis
from jarvis.core.ui import manual_tests as mt

ROOT = Path(__file__).resolve().parents[1]


def _sections(text):
    """heading -> lines under it."""
    out, cur = {}, None
    for kind, line in mt.to_display(text):
        if kind == "heading":
            cur = line
            out[cur] = []
        elif cur:
            out[cur].append((kind, line))
    return out


def test_file_is_found_and_readable():
    assert mt.PATH == ROOT / "MANUAL_TESTS.md"
    assert mt.load() and mt.tests_count(mt.load()) >= 1


def test_list_is_updated_for_this_version():
    # CLAUDE.md: every version bump updates MANUAL_TESTS.md (remove what passed, add what's new, then
    # change its "For version:" line). This fails until that is done.
    assert mt.file_version(mt.load()) == jarvis.__version__


def test_every_test_has_steps_an_expected_result_and_a_date():
    for heading, lines in _sections(mt.load()).items():
        assert heading.split(".")[0].isdigit(), f"number the test: {heading}"
        assert any(k == "text" and l.startswith("Added:") for k, l in lines), f"'Added:' missing in {heading}"
        steps = [l for k, l in lines if k == "step"]
        assert steps, f"no numbered steps in {heading}"
        assert any("Expected" in s for s in steps), f"no expected result in {heading}"


def test_friends_get_the_file_in_the_zip():
    ignored = [ln.split()[0] for ln in (ROOT / ".gitattributes").read_text().splitlines()
               if "export-ignore" in ln and not ln.startswith("#")]
    assert not any(fnmatch.fnmatch("MANUAL_TESTS.md", pat) for pat in ignored)


def test_to_display():
    md = "# Title\n\nFor version: 1.2.3\n\n## 1. Thing\nAdded: today\n- a **bold** `x`\n1. Do it. Expected: ok\n\n\n"
    assert mt.to_display(md) == [
        ("title", "Title"), ("blank", ""), ("text", "For version: 1.2.3"), ("blank", ""),
        ("heading", "1. Thing"), ("text", "Added: today"), ("bullet", "• a bold x"),
        ("step", "1. Do it. Expected: ok"), ("blank", "")]
    assert mt.file_version(md) == "1.2.3" and mt.file_version("nothing") is None
    assert mt.tests_count(md) == 1


def test_missing_file(tmp_path):
    assert mt.load(tmp_path / "nope.md") is None


def test_settings_question_mark_opens_the_list(monkeypatch):
    from jarvis.core import config, secrets
    from jarvis.core.ui import settings_window as sw
    monkeypatch.setattr(secrets, "get_api_key", lambda: None)
    try:
        win = sw.SettingsWindow(None, dict(config.DEFAULTS), {}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        top = win.show_manual_tests()
        assert top is not None and "real PC" in top.title()
        top.destroy()
    finally:
        win.win.destroy()


def test_parse_tests_reads_every_test():
    tests = mt.parse_tests(mt.load())
    assert len(tests) == mt.tests_count(mt.load())
    for t in tests:
        assert t.time and mt.short_time(t.time), t.name
        main = [s for s in t.steps if not s.extra]
        assert main and all(s.expect for s in main), f"every main step says what to expect: {t.name}"


def test_parse_tests_small():
    md = ("## 1. Thing\nAdded: today\nTime: about 5 minutes\nNeeds a mic.\n"
          "1. Do it. Expected: ok\n2. Extra: try more. Expected: fine\n")
    (t,) = mt.parse_tests(md)
    assert t.name == "1. Thing" and t.info == ["Needs a mic."] and mt.short_time(t.time) == "5 min"
    assert [(s.n, s.do, s.expect, s.extra) for s in t.steps] == [
        (1, "Do it.", "ok", False), (2, "Try more.", "fine", True)]


def test_results_are_saved_logged_and_reported(jarvis_home, caplog):
    import datetime as dt
    import logging
    from jarvis.core import test_results as tr
    res = tr.load("1.0")
    assert res == {}
    caplog.set_level(logging.INFO)
    tr.record("1.0", res, "1. A", tr.PASSED, today=dt.date(2026, 12, 3))
    tr.record("1.0", res, "2. B", tr.FAILED, step="Step 3", note="no sound. key AIzaSyA1234567890abcdefghijklmnopqrstu")
    assert "manual test 2. B: Failed (at Step 3)" in caplog.text and "AIzaSy" not in caplog.text
    assert tr.load("1.0") == res and tr.load("2.0") == {}       # a new list starts empty
    assert tr.progress_line(res, 3) == "2 of 3 done: 1 passed, 1 failed"
    text = tr.report(res, ["1. A", "2. B", "3. C"], "1.0", self_check="[PASS] Mic: fine")
    assert "Went wrong at: Step 3" in text and "Not done yet: 3. C" in text and "[PASS] Mic" in text
    assert "AIzaSy" not in text
    one = tr.report(res, ["1. A", "2. B"], "1.0", only="2. B")
    assert "1. A" not in one and "no sound" in one
    tr.clear("1.0", res, "2. B")
    assert tr.load("1.0") == {"1. A": res["1. A"]}


def test_tests_window_result_buttons(jarvis_home):
    from jarvis.core import test_results as tr
    try:
        import customtkinter as ctk
        root = ctk.CTk()
        root.withdraw()
    except Exception as e:
        pytest.skip(f"Tk unavailable: {e}")
    opened = []
    try:
        top = mt.open_window(ctk, root, open_url=opened.append)
        tl = top.test_list
        first, second = tl.cards[0], tl.cards[1]
        assert first.is_open and not second.is_open                 # the first one not done is open
        first.pick(tr.PASSED)
        assert not first.is_open and second.is_open and first.problem is None
        second.pick(tr.FAILED)
        assert second.problem is not None                            # "What went wrong?" opens
        second.note.insert("1.0", "It said nothing")
        second.step_var.set("Step 2")
        second.send()
        assert len(opened) == 1 and "github.com" in opened[0]
        assert tl.results[second.test.name]["note"] == "It said nothing"
        assert tr.load(tl.version)[second.test.name]["step"] == "Step 2"
        assert "2 of" in tl.progress.cget("text")
        second._change()                                             # click the pill to pick again
        assert second.test.name not in tl.results and second.problem is None
        tl.deliver(copy=True)
        assert "Passed" in top.clipboard_get()
        top.destroy()
    finally:
        root.destroy()
