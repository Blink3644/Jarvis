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
