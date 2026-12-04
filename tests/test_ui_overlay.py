import threading
import time

import pytest

from jarvis.core.ui import overlay, tray


def test_autohide_clock():
    now = [100.0]
    h = overlay.AutoHide(8, clock=lambda: now[0])
    assert not h.expired()
    h.touch(0)
    now[0] = 107
    assert not h.expired()
    now[0] = 108.1
    assert h.expired()
    h.touch(0)
    h.hold = True
    now[0] = 500
    assert not h.expired()
    h.hold = False
    h.touch(1000)  # long text stays longer
    now[0] = 520
    assert not h.expired()


def test_tray_state_mapping_and_icons():
    assert tray.icon_state("ptt") == "listening"
    assert tray.icon_state("busy") == "thinking"
    assert tray.icon_state("mic_lost") == "warning"
    assert tray.icon_state("whatever") == "idle"
    for s in tray.STATES:
        img = tray.make_icon(s, 32)
        assert img.size == (32, 32)
        assert tray.make_icon(s, 32) is img  # cached


def test_tray_set_state_without_icon():
    t = tray.Tray(lambda: None, lambda m: None, lambda: None)
    t.set_state("busy")
    assert t.state == "thinking"
    t.set_muted(True)
    assert t._shown() == "muted"
    t.warn("x")  # no icon yet: no error


def test_overlay_smoke_threaded():
    ov = overlay.Overlay({"theme": "hud", "overlay_hide_s": 0.2}, offscreen=True)
    if not ov.start(timeout=5):
        pytest.skip("Tk unavailable")

    def work():
        ov.status("listen")
        ov.user_text("what time is it")
        ov.reply_text("It is ")
        ov.set_speaking(True)
        ov.set_level(0.7)
        ov.reply_text("nine.", final=True)
        ov.set_speaking(False)
        ov.status("idle")
        ov.set_theme("minimal")
        ov.notice("hello")
    th = threading.Thread(target=work)
    th.start()
    th.join()
    time.sleep(0.4)
    ov.stop()
    time.sleep(0.2)
    assert not ov.failed


def test_clamp_pos_keeps_panel_on_the_desktop():
    desk = (0, 0, 1920, 1080)
    assert overlay.clamp_pos(100, 200, (400, 80), desk) == (100, 200)        # on screen: unchanged
    assert overlay.clamp_pos(5000, 3000, (400, 80), desk) == (1860, 1020)    # unplugged monitor: pulled back
    assert overlay.clamp_pos(-9000, -50, (400, 80), desk) == (-340, 0)       # a bit hanging off the left is fine
    # a second monitor left of the main one (negative x) is still a valid spot
    assert overlay.clamp_pos(-1500, 300, (400, 80), (-1920, 0, 1920, 1080)) == (-1500, 300)


def test_tray_move_panel_toggle():
    moving, calls = [False], []
    t = tray.Tray(lambda: None, lambda m: None, lambda: None,
                  on_move_panel=calls.append, is_moving=lambda: moving[0])
    t._toggle_move()
    assert calls == [True]
    moving[0] = True
    t._toggle_move()
    assert calls == [True, False]
    t.refresh_menu()  # no icon yet: no error


def test_overlay_move_mode_threaded():
    done = []
    ov = overlay.Overlay({"theme": "hud", "overlay_hide_s": 0.2}, offscreen=True, on_move_done=lambda: done.append(1))
    if not ov.start(timeout=5):
        pytest.skip("Tk unavailable")
    ov.set_move_mode(True)
    time.sleep(0.3)
    assert ov.move_mode and ov.visible
    assert ov._text_block() == [("fg", overlay.MOVE_HINT)]
    ov.call(ov._finish_move)          # same as double-clicking the panel
    time.sleep(0.3)
    assert not ov.move_mode and done == [1]
    ov.stop()
    time.sleep(0.2)
    assert not ov.failed


def test_tray_tooltip_says_why_icon_is_grey_or_red():
    t = tray.Tray(lambda: None, lambda m: None, lambda: None)
    assert t._tip().startswith("Jarvis ") and " - " not in t._tip()
    t.set_muted(True)
    assert t._tip().endswith(" - mic muted")
    t.set_muted(False)
    t.set_state("mic_lost")
    assert t._tip().endswith(" - microphone missing")


def test_panel_does_not_snap_back_mid_drag():
    ov = overlay.Overlay({"theme": "hud", "overlay_pos": [100, 100]})
    calls = []
    ov.root = type("R", (), {"geometry": lambda self, g: calls.append(g)})()
    ov._drag = (5, 5)
    ov._place()
    assert calls == ["400x80"]                 # size only, position left to the drag


def test_dpi_aware_before_the_first_window(monkeypatch):
    """Panel positions are saved in screen pixels. The process must be DPI aware from the start:
    customtkinter switches it on when the settings window first opens, so without this a spot saved
    after opening settings (real pixels) lands somewhere else on the next start (scaled pixels)."""
    tkinter = pytest.importorskip("tkinter")
    order = []
    monkeypatch.setattr(overlay, "make_dpi_aware", lambda: order.append("dpi"))

    def no_tk(*a, **k):
        order.append("tk")
        raise RuntimeError("no display in this test")
    monkeypatch.setattr(tkinter, "Tk", no_tk)
    ov = overlay.Overlay({"theme": "hud"})
    ov._run()
    assert order[:2] == ["dpi", "tk"] and ov.failed


def test_make_dpi_aware_uses_per_monitor_mode_like_customtkinter():
    calls = []
    shcore = type("S", (), {"SetProcessDpiAwareness": lambda self, v: calls.append(v)})()
    overlay.make_dpi_aware(type("W", (), {"shcore": shcore})())
    assert calls == [2]
    overlay.make_dpi_aware(None)          # not Windows: does nothing, doesn't raise
