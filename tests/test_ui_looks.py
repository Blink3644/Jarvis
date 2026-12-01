"""The pop-up's looks: each one draws and animates in every state without errors."""
import pytest

from jarvis.core.ui import looks, overlay
from jarvis.core.ui import settings_window as sw

STATES = ["idle", "listening", "thinking", "speaking", "notice"]


def ctx(state, move=False, user="what's the weather like tomorrow?", body="Cloudy, sir, high of 14.", dim=False):
    return {"state": state, "word": looks.WORDS.get("move" if move else state, ""), "user": user,
            "body": body, "body_dim": dim, "move": move}


@pytest.fixture(scope="module")
def canvas():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display for Tk")
    root.withdraw()
    c = tk.Canvas(root)
    yield c
    root.destroy()


def test_every_look_is_in_settings():
    assert set(looks.LABELS) == set(looks.LOOKS)
    assert sw.THEME_LABELS == looks.LABELS
    assert "hud" in looks.LOOKS                     # old configs keep working: hud is Arc Reactor
    assert len(looks.LOOKS) >= 5
    assert isinstance(looks.get("not-a-look"), looks.ArcReactor)


def test_mix():
    assert looks.mix("#000000", "#ffffff", 0) == "#000000"
    assert looks.mix("#000000", "#ffffff", 1) == "#ffffff"
    assert looks.mix("#000000", "#ffffff", 0.5) == "#7f7f7f"


@pytest.mark.parametrize("key", sorted(looks.LOOKS))
def test_look_draws_and_animates_every_state(canvas, key):
    look = looks.get(key)
    for st in STATES:
        for move in (False, True):
            canvas.delete("all")
            w, h = look.draw(canvas, ctx(st, move))
            assert w == look.width and 40 <= h < 400
            for phase in (0.0, 0.4, 1.7, 33.3):
                look.frame(canvas, ctx(st, move), phase, 0.8)
    # long replies make the panel taller, empty ones still leave room for the orb
    canvas.delete("all")
    _, short = look.draw(canvas, ctx("speaking"))
    canvas.delete("all")
    _, tall = look.draw(canvas, ctx("speaking", body="word " * 200))
    assert tall > short
    canvas.delete("all")
    look.draw(canvas, ctx("listening", user="", body="Go ahead, I'm listening.", dim=True))


def test_rounded_rect_is_one_group(canvas):
    canvas.delete("all")
    tag = looks.rrect(canvas, 0, 0, 100, 50, 10, fill="#000000", outline="#ffffff")
    assert len(canvas.find_withtag(tag)) == 14     # 2 bars + 4 corners, 4 edges + 4 arcs


def test_overlay_ctx_words():
    ov = overlay.Overlay({"theme": "orbit"}, offscreen=True)
    ov.orb, ov.user_line, ov.reply = "thinking", "how long is the timer?", ""
    ov.label = overlay.STATUS_LABEL["busy"]
    c = ov._ctx()
    assert (c["state"], c["word"], c["user"], c["body_dim"]) == ("thinking", "THINKING", "how long is the timer?", True)
    ov.orb, ov.notice_on, ov.user_line, ov.reply = "idle", True, "", "I've hit my limit."
    assert ov._ctx()["word"] == "HEADS UP" and ov._ctx()["body"] == "I've hit my limit."
    ov.move_mode = True
    c = ov._ctx()
    assert c["word"] == "MOVE MODE" and c["body"] == overlay.MOVE_HINT and c["user"] == ""


def test_preview_shows_then_restores():
    now = [100.0]
    ov = overlay.Overlay({"theme": "minimal", "overlay_hide_s": 60}, offscreen=True, clock=lambda: now[0])
    if not ov.start(timeout=5):
        pytest.skip("Tk unavailable")
    import time
    try:
        ov.preview_look("neon")
        time.sleep(0.3)
        assert ov.visible and isinstance(ov.look, looks.Neon) and ov.cfg["theme"] == "minimal"
        now[0] += overlay.PREVIEW_S + 1
        time.sleep(0.3)
        assert not ov.visible and isinstance(ov.look, looks.Minimal) and ov.preview is None
    finally:
        ov.stop()
        time.sleep(0.2)
    assert not ov.failed
