"""Settings-window themes (jarvis/core/ui/settings_themes.py): one per pop-up look, standard by default."""
from jarvis.core import config
from jarvis.core.ui import looks, settings_themes as st, style
from jarvis.core.ui.settings_window import build_cfg


def test_one_theme_per_popup_look_and_standard_is_default():
    assert set(st.LABELS) == {"standard"} | set(looks.LOOKS)
    assert set(st.THEMES) == set(looks.LOOKS) == set(st.DECOR)
    assert config.DEFAULTS["settings_theme"] == "standard"


def test_every_palette_sets_every_colour_it_needs():
    for key, (pal, btn_text, radius, family, border) in st.THEMES.items():
        for name in ("WINDOW_BG", "SIDEBAR_BG", "CARD_BG", "INNER_BG", "FIELD_BG", "FIELD_BORDER", "MENU_BG",
                     "MENU_BUTTON", "TEXT", "MUTED", "SELECTED_BG", "HOVER_BG", "ACCENT", "ACCENT_HOVER",
                     "ACCENT_TEXT"):
            assert pal[name].startswith("#") and len(pal[name]) == 7, (key, name)
        assert btn_text.startswith("#") and radius >= 0


def test_apply_and_back_to_standard():
    standard = dict(style._OVERRIDES)
    try:
        assert st.apply("tactical") == "tactical"
        assert style.ACCENT == ("#35d8ff", "#35d8ff")           # plain colours work in light and dark mode
        assert style._OVERRIDES["CTkFrame"]["corner_radius"] == 0
        assert style._OVERRIDES["CTkFont"]["family"] == st.MONO
        assert style.SECONDARY["border_color"] == style.FIELD_BORDER
    finally:
        assert st.apply("standard") == "standard"
    assert style._OVERRIDES == standard
    assert style.ACCENT == style.STANDARD["ACCENT"]


def test_unknown_theme_falls_back_to_standard():
    assert st.apply("not-a-theme") == "standard"
    assert st.apply(None) == "standard"


def test_build_cfg_checks_the_choice():
    cfg, errors = build_cfg(dict(config.DEFAULTS), {"settings_theme": "neon"})
    assert not errors and cfg["settings_theme"] == "neon"
    _cfg, errors = build_cfg(dict(config.DEFAULTS), {"settings_theme": "rainbow"})
    assert errors


def test_badges_are_drawn_at_double_size_for_sharp_screens():
    for key in st.THEMES:
        if key == "minimal":
            img = st.orb_image(12, "#8ab4f8", scale=2)
            assert img.size == (24, 24)
            continue
        img = st.badge_image(key, "#061a26", scale=2)
        assert img.width == 2 * st.BADGE_W, key
        assert 40 < img.height < 400, key


def test_badges_are_smooth_not_jagged():
    # A smooth (anti-aliased) drawing has in-between colours along its edges, not just a few flat ones.
    img = st.badge_image("orbit", "#081a24", scale=2)
    assert len(set(img.getdata())) > 200


def test_wave_line_is_segmented_and_louder_in_the_middle():
    bars = st.wave_bars(500)
    assert len(bars) == 100
    xs = [b[0] for b in bars]
    assert all(b - a == 5 for a, b in zip(xs, xs[1:]))        # evenly spaced separate bars
    mid = max(h for _x, h, _c in bars[40:60])
    edge = max(h for _x, h, _c in bars[:10])
    assert mid > edge and all(2 <= h <= 8 for _x, h, _c in bars)


def test_saving_a_new_theme_redraws_the_open_window(monkeypatch):
    import pytest
    from jarvis.core import secrets
    from jarvis.core.ui import settings_window as sw
    monkeypatch.setattr(secrets, "get_api_key", lambda: None)
    try:
        win = sw.SettingsWindow(None, dict(config.DEFAULTS), {}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        assert win.look == "standard"
        win.show_page("About")
        old_status = win.status
        win.vars["settings_theme"].set(st.LABELS["neon"])
        win.save()
        assert win.look == "neon" and win.cfg["settings_theme"] == "neon"
        assert win.page == "About"                         # stays on the page you were on
        assert win.status is not old_status and win.status.winfo_exists()
        assert win.status.cget("text") == "Saved."
        assert style.CARD_BG == (st.THEMES["neon"][0]["CARD_BG"],) * 2
        win._ensure_all()                                  # other pages are filled in after the swap
        assert win.vars["settings_theme"].get() == st.LABELS["neon"]
        assert config.load()["settings_theme"] == "neon"
        win.save()                                         # same theme again: no redraw
        assert win.status.winfo_exists()
        win.vars["settings_theme"].set(st.LABELS["standard"])
        win.save()
        assert win.look == "standard" and style.ACCENT == style.STANDARD["ACCENT"]
    finally:
        st.apply("standard")
        win.close()
