"""The pop-up's looks: each one paints and animates in every state, smoothly (no Tk needed)."""
import sys
import time

import pytest

from jarvis.core.ui import layered, looks, overlay
from jarvis.core.ui import settings_window as sw

STATES = ["idle", "listening", "thinking", "speaking", "notice"]


def ctx(state, move=False, user="what's the weather like tomorrow?", body="Cloudy, sir, high of 14.", dim=False):
    return {"state": state, "word": looks.WORDS.get("move" if move else state, ""), "user": user,
            "body": body, "body_dim": dim, "move": move}


def test_every_look_is_in_settings():
    assert set(looks.LABELS) == set(looks.LOOKS)
    assert sw.THEME_LABELS == looks.LABELS
    assert "hud" in looks.LOOKS                     # old configs keep working: hud is Arc Reactor
    assert len(looks.LOOKS) >= 5
    assert isinstance(looks.get("not-a-look"), looks.ArcReactor)


def test_mix_and_wrap():
    assert looks.mix("#000000", "#ffffff", 0) == "#000000"
    assert looks.mix("#000000", "#ffffff", 1) == "#ffffff"
    f = looks.font("ui", 14)
    lines = looks.wrap("one two three " + "x" * 200, f, 120)
    assert all(f.getlength(ln) <= 120 for ln in lines) and lines[0] == "one two three"


@pytest.mark.parametrize("key", sorted(looks.LOOKS))
@pytest.mark.parametrize("k", [1.0, 1.5])
def test_look_paints_and_animates_every_state(key, k):
    look = looks.get(key)
    for st in STATES:
        for move in (False, True):
            img = look.render(ctx(st, move), k)
            assert img.mode == "RGBA" and img.size == look.size
            assert img.size[0] == round(look.width * k) and 40 * k <= img.size[1] < 400 * k
            for phase in (0.0, 0.4, 1.7, 33.3):
                frame = look.compose(phase, 0.8)
                assert frame.size == img.size
    # long replies make the panel taller
    _, short = look.render(ctx("speaking"), k).size
    _, tall = look.render(ctx("speaking", body="word " * 200), k).size
    assert tall > short


@pytest.mark.parametrize("key", sorted(looks.LOOKS))
def test_edges_are_smooth(key):
    """Rounded corners and glows fade out (partly see-through pixels), never a hard stair-step only."""
    img = looks.get(key).render(ctx("speaking"))
    alphas = set(img.getchannel("A").getdata())
    assert 0 in alphas or key in ("hud", "tactical")      # the corners are see-through
    assert len([a for a in alphas if 0 < a < 255]) > 10    # anti-aliased edge pixels exist


def test_animation_frame_is_fast_enough():
    look = looks.get("orbit")
    look.render(ctx("speaking"))
    t = time.perf_counter()
    for i in range(10):
        look.compose(i * 0.03, 0.6)
    assert (time.perf_counter() - t) / 10 < 0.08              # generous for slow CI machines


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
    try:
        ov.preview_look("neon")
        time.sleep(0.4)
        assert ov.visible and isinstance(ov.look, looks.Neon) and ov.cfg["theme"] == "minimal"
        now[0] += overlay.PREVIEW_S + 1
        time.sleep(0.4)
        assert not ov.visible and isinstance(ov.look, looks.Minimal) and ov.preview is None
    finally:
        ov.stop()
        time.sleep(0.2)
    assert not ov.failed


@pytest.mark.skipif(sys.platform != "win32", reason="layered windows are Windows only")
def test_windows_uses_the_smooth_see_through_window():
    ov = overlay.Overlay({"theme": "glass", "overlay_hide_s": 60}, offscreen=True)
    if not ov.start(timeout=5):
        pytest.skip("Tk unavailable")
    try:
        ov.status("listen")
        ov.set_speaking(True)
        ov.set_level(0.5)
        time.sleep(0.6)
        assert ov.visible and ov.layered          # UpdateLayeredWindow worked, no fallback
    finally:
        ov.stop()
        time.sleep(0.2)
    assert not ov.failed and layered.available()
