"""Results of the manual tests (MANUAL_TESTS.md): Passed, Mixed or Failed, set in the Tests window.

Saved in %APPDATA%/Jarvis/test_results.json per test-list version (a new version's list starts empty),
written to the log, and sent to the owner as a filled-in GitHub issue (the same route as Send feedback,
labelled "feedback", which the developers pick up). Nothing is sent until the user presses Create there.
"""
import datetime as dt
import json
import logging

from . import feedback, paths

log = logging.getLogger(__name__)

PASSED, MIXED, FAILED = "passed", "mixed", "failed"
LABELS = {PASSED: "Passed", MIXED: "Mixed", FAILED: "Failed"}
MORE_THAN_ONE = "More than one"


def _file():
    return paths.data_dir() / "test_results.json"


def load(version: str) -> dict:
    """{test name: {"result", "date", "step", "note"}} for this version of the list."""
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    got = data.get(version) if isinstance(data, dict) else None
    return got if isinstance(got, dict) else {}


def save(version: str, results: dict) -> None:
    """Only this version's results are kept: a new list starts fresh."""
    _file().write_text(json.dumps({version: results}, indent=1), encoding="utf-8")


def record(version: str, results: dict, test: str, result: str, step: str = "", note: str = "",
           today=None) -> dict:
    """Set one test's result, save it and log it. Returns the entry."""
    if result not in LABELS:
        raise ValueError(result)
    entry = {"result": result, "date": (today or dt.date.today()).isoformat(), "step": step or "",
             "note": (note or "").strip()}
    results[test] = entry
    save(version, results)
    log.info("manual test %s: %s%s%s", test, LABELS[result],
             f" (at {step})" if step and result != PASSED else "",
             f": {feedback.clean(entry['note'])}" if entry["note"] and result != PASSED else "")
    return entry


def clear(version: str, results: dict, test: str) -> None:
    if results.pop(test, None) is not None:
        save(version, results)
        log.info("manual test %s: result cleared", test)


def counts(results: dict) -> dict:
    return {r: sum(1 for e in results.values() if e.get("result") == r) for r in LABELS}


def progress_line(results: dict, total: int) -> str:
    c = counts(results)
    done = sum(c.values())
    if not done:
        return f"0 of {total} done"
    parts = [f"{c[r]} {LABELS[r].lower()}" for r in LABELS if c[r]]
    return f"{done} of {total} done: " + ", ".join(parts)


def one_text(test: str, entry: dict) -> str:
    """One test's result as plain text."""
    lines = [f"{test}: {LABELS[entry['result']]} ({entry['date']})"]
    if entry["result"] != PASSED:
        if entry.get("step"):
            lines.append(f"Went wrong at: {entry['step']}")
        if entry.get("note"):
            lines.append(f"What happened: {entry['note']}")
    return "\n".join(lines)


def report(results: dict, tests: list, version: str, only: str | None = None, self_check: str = "") -> str:
    """The text that goes to the owner. `only` = one test's name; else every test with a result.
    `tests` is the list of test names in order (so the summary follows the list)."""
    names = [only] if only else [t for t in tests if t in results]
    head = (f"Manual test result, list for version {version}" if only else
            f"Manual test results, list for version {version}: {progress_line(results, len(tests))}")
    body = [head, ""] + ["\n".join([one_text(n, results[n]), ""]) for n in names if n in results]
    if not only:
        left = [t for t in tests if t not in results]
        if left:
            body += ["Not done yet: " + ", ".join(left), ""]
    if self_check.strip():
        body += ["Self-check:", self_check.strip()]
    return feedback.clean("\n".join(body).strip())


def issue_link(text: str, include_log: bool) -> str:
    """A filled-in GitHub issue (labelled "feedback" by its form); the user presses Create."""
    return feedback.issue_url("test", text, feedback.system_info(), feedback.log_tail() if include_log else "")


def copy_text(text: str, include_log: bool) -> str:
    return feedback.as_text("test", text, feedback.system_info(), feedback.log_tail() if include_log else "")
