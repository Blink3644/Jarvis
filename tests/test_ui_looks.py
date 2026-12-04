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


@pytest.mark.parametrize("key", sorted(looks.LOOKS))
def test_orb_on_the_right_mirrors_the_layout(key):
    left, right = looks.get(key), looks.get(key, right=True)
    a, b = left.render(ctx("speaking")), right.render(ctx("speaking"))
    assert a.size == b.size
    for phase in (0.0, 0.5, 2.0):
        assert right.compose(phase, 0.7).size == b.size
    if key == "waveform":                      # its bars span the whole width: nothing to move
        return
    assert a.tobytes() != b.tobytes()
    if left.sprite_boxes():                    # the orb (first moving part) moves to the right half
        mid = lambda box: (box[0] + box[2]) / 2
        assert mid(left.sprite_boxes()[0]) < left.width / 2 < mid(right.sprite_boxes()[0])


def test_width_is_clamped_per_look():
    for key, cls in looks.LOOKS.items():
        normal = cls.width
        assert looks.get(key).width == normal
        assert looks.get(key, width=normal * 5).width == pytest.approx(normal * cls.MAX_W)
        assert looks.get(key, width=10).width == pytest.approx(normal * cls.MIN_W)
        wide = looks.get(key, width=normal * 1.4)
        assert wide.render(ctx("speaking")).size[0] == round(normal * 1.4)
        # a wider panel fits more words per line, so a long reply is not taller
        long = ctx("speaking", body="word " * 80)
        assert wide.render(long).size[1] <= looks.get(key).render(long).size[1]


def test_spinning_parts_never_jump():
    look = looks.get("orbit")
    look.spin("ring", 40, 0.0)
    prev, t = look.spin("ring", 40, 0.02), 0.02
    for speed in (300, 300, 300, 10, 10, 150):        # state changes: idle -> speaking -> thinking ...
        for _ in range(10):
            t += 0.02
            ang = look.spin("ring", speed, t)
            step = (ang - prev) % 360
            assert step < 0.02 * 300 + 0.01             # never more than the fastest speed allows
            prev = ang


def test_overlay_uses_saved_width_and_orb_side():
    ov = overlay.Overlay({"theme": "neon", "orb_side": "right", "overlay_widths": {"neon": 500}}, offscreen=True)
    look = ov._make_look()
    assert isinstance(look, looks.Neon) and look.right and look.width == 500
    ov.cfg.update(orb_side="left", overlay_widths={"orbit": 600})
    look = ov._make_look()
    assert not look.right and look.width == looks.Neon.width          # the width saved for another look
    ov.cfg["overlay_widths"] = "junk"                                   # a hand-edited config never crashes
    assert ov._make_look().width == looks.Neon.width
    ov.preview = ("orbit", 0, "right")                                  # Settings previews the unsaved side
    assert ov._make_look().right


class _Ev:
    def __init__(self, x, x_root, y_root=300):
        self.x, self.x_root, self.y_root = x, x_root, y_root


def test_resize_in_move_mode_saves_width():
    saved = []
    ov = overlay.Overlay({"theme": "minimal", "overlay_hide_s": 60}, offscreen=True,
                         on_moved=lambda x, y: saved.append((x, y)))
    if not ov.start(timeout=5):
        pytest.skip("Tk unavailable")
    try:
        ov.set_move_mode(True)
        time.sleep(0.4)
        done = []

        def drag():
            w0, k = ov.size[0], ov.k
            assert ov._edge(2) == "l" and ov._edge(w0 - 2) == "r" and ov._edge(w0 // 2) is None
            x0 = ov.root.winfo_x() + w0 - 3
            ov._press(_Ev(w0 - 3, x0))
            ov._motion(_Ev(0, x0 + int(60 * k)))
            ov._release(_Ev(0, x0 + int(120 * k)))
            done.append((w0, ov.size[0]))
        ov.call(drag)
        time.sleep(0.6)
        (w0, w1), = done
        assert w1 > w0
        assert ov.cfg["overlay_widths"]["minimal"] == round(ov.look.width) > looks.Minimal.width
        assert saved                                       # the app saves config.json from on_moved
    finally:
        ov.stop()
        time.sleep(0.2)
    assert not ov.failed


LONG = ("About 4 to 5 minutes a side for medium-rare, sir. Let it rest for five minutes after, "
        "and check it with a thermometer if you have one.")


@pytest.mark.parametrize("key", sorted(looks.LOOKS))
@pytest.mark.parametrize("right", [False, True])
def test_size_setting_scales_the_whole_panel_evenly(key, right):
    """Settings > Look > Size: every size is the same panel, larger or smaller. Text breaks into the same
    lines (no re-flow) and the picture grows in proportion, so the box keeps its shape."""
    c = ctx("speaking", user="how long do steaks take on the grill?", body=LONG)
    base = looks.get(key, None, right)
    base.render(c, 1.0)
    lines = [t[2] for t in base.texts]
    for k in (0.75, 0.9, 1.15, 1.25, 1.5, 1.875, 2.25):        # Size 75-150 % times Windows display scaling
        lk = looks.get(key, None, right)
        img = lk.render(c, k)
        assert [t[2] for t in lk.texts] == lines, (key, k)
        assert abs(img.width - base.base.width * k) <= 1, (key, k)
        assert abs(img.height - base.base.height * k) <= 2, (key, k)
        assert lk.compose(0.5, 0.5).size == img.size


def test_fonts_keep_fractional_sizes():
    """Rounding text to whole pixels made it grow a little more or less than the rest of the panel."""
    assert looks.font("ui", 13 * 1.25).size == pytest.approx(16.25)
    assert looks.font("ui", 13 * 1.25) is looks.font("ui", 16.25)   # cached
    assert looks.font("ui", 2).size == 6                              # never unreadably small
