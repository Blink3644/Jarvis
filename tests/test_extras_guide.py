"""Extra features guide (jarvis/core/ui/extras_guide.py)."""
import pytest

from jarvis.core import config
from jarvis.core.ui import extras_guide as eg


def test_every_feature_is_complete_and_says_its_hardware():
    keys = set()
    for f in eg.FEATURES:
        assert f.key not in keys
        keys.add(f.key)
        assert f.hw in eg.HW_TAGS and f.hw_text.startswith("Hardware:")
        assert f.tip and f.short and f.about
        assert bool(f.sets) != bool(f.settings_page), f.key      # set here, or finished in Settings
        assert bool(f.off) == bool(f.sets), f.key                 # what's turned on here can be turned off
        assert set(f.off) == set(f.sets), f.key
        assert (f.on_check is not None) == bool(f.settings_page), f.key
        for k in f.sets:
            assert k in config.DEFAULTS, k
        for fl in f.fields:
            assert fl.key in config.DEFAULTS, fl.key
    assert "graphics card" in eg.BY_KEY["better_hearing"].hw_text and eg.BY_KEY["better_hearing"].hw == "gpu"


def test_settings_pages_exist():
    from jarvis.core.ui.settings_window import PAGES
    for f in eg.FEATURES:
        if f.settings_page:
            assert f.settings_page in PAGES


def test_apply_features():
    base = dict(config.DEFAULTS)
    cfg, pages = eg.apply_features(base, ["morning_brief", "remember_chats", "spotify", "clip_that",
                                          "jamaican_voice"],
                                   {"morning_brief_time": "7:30 am", "home_city": " Leeds "})
    assert cfg["morning_brief"] is True and cfg["morning_brief_time"] == "07:30" and cfg["home_city"] == "Leeds"
    assert cfg["history_mode"] == "remember"
    assert cfg["personality"] == "jamaican" and cfg["tts_voice"] == "jamaican"
    assert pages == ["Integrations"]                                     # once, even for two features
    assert base == dict(config.DEFAULTS)                                 # input untouched
    cfg2, pages2 = eg.apply_features(base, ["better_hearing", "linked_pcs"], {})
    assert cfg2["stt_gpu"] is True and pages2 == ["Linked PCs"]


def test_problem_checks_the_brief_time():
    f = eg.BY_KEY["morning_brief"]
    assert eg.problem(f, {"morning_brief_time": "soon"})
    assert eg.problem(f, {"morning_brief_time": "08:00"}) is None
    assert eg.problem(eg.BY_KEY["spotify"], {}) is None


def test_gpu_verdict():
    assert "couldn't find" in eg.gpu_verdict([])
    assert "should work" in eg.gpu_verdict(["Microsoft Basic Display", "AMD Radeon RX 7800 XT"])
    assert "built-in" in eg.gpu_verdict(["Intel(R) UHD Graphics 620"])


def make(monkeypatch, hooks=None):
    try:
        return eg.ExtrasGuide(None, dict(config.DEFAULTS), hooks or {}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")


def test_window_flow(monkeypatch):
    applied, opened = [], []
    g = make(monkeypatch, {"apply": applied.append, "open_settings": opened.append, "gpu_names": lambda: []})
    try:
        g.next()                                           # nothing ticked: stays and says why
        assert g.screen == 0 and g.problem_lab.cget("text")
        for k in ("morning_brief", "better_hearing", "spotify", "learn_about_me"):
            g.pick_vars[k].set(True)
        g._count()
        assert g.next_btn.cget("text") == "Next (4 changes)"
        g.next()
        assert g.screen == 1 and g.picked[0] == "morning_brief"
        g.values["morning_brief_time"].set("whenever")
        g.next()
        assert g.screen == 1                               # bad time
        g.values["morning_brief_time"].set("07:15")
        g.next()                                           # learn_about_me
        g.skip()                                           # leave it off
        assert g.picked == ["morning_brief", "spotify", "better_hearing"] and g.screen == 2
        g.next(); g.next()
        assert g.next_btn.cget("text") == "Save"
        g.next()
        assert g.done and applied
        cfg = config.load()
        assert cfg["morning_brief"] and cfg["morning_brief_time"] == "07:15" and cfg["stt_gpu"]
        assert not cfg["learn_about_me"]
        assert opened == ["Integrations"]
    finally:
        g.close()


def test_turn_off_restores_the_off_values():
    on, _ = eg.apply_features(dict(config.DEFAULTS), ["jamaican_voice", "better_hearing"], {})
    off, pages = eg.apply_features(on, [], {}, ["jamaican_voice", "better_hearing"])
    assert off["personality"] == "butler" and off["tts_voice"] == config.DEFAULTS["tts_voice"]
    assert off["stt_gpu"] is False and pages == []


def test_window_starts_from_current_settings(monkeypatch):
    from jarvis.pc import obs_clip, spotify
    monkeypatch.setattr(spotify, "get_refresh_token", lambda: "tok")
    monkeypatch.setattr(obs_clip, "get_password", lambda: None)
    cfg = {**config.DEFAULTS, "morning_brief": True, "learn_about_me": True, "calendar_enabled": True}
    applied, opened = [], []
    try:
        g = eg.ExtrasGuide(None, cfg, {"apply": applied.append, "open_settings": opened.append}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        ticked = {k for k, v in g.pick_vars.items() if v.get()}
        assert ticked == {"morning_brief", "learn_about_me", "spotify", "calendar"}
        assert g.was_on == ticked
        g.next()                                            # nothing changed yet
        assert g.screen == 0 and "Nothing changed" in g.problem_lab.cget("text")
        g.pick_vars["learn_about_me"].set(False)            # turn one off
        g.pick_vars["spotify"].set(False)                   # set up in Settings: ignored here
        g._count()
        assert g.next_btn.cget("text") == "Next (1 change)"
        g.next()
        assert g.next_btn.cget("text") == "Save"            # straight to the summary
        g.next()
        saved = config.load()
        assert saved["learn_about_me"] is False and saved["morning_brief"] is True
        assert opened == []
    finally:
        g.close()


def test_one_hover_box_per_row(monkeypatch):
    """Each row on the pick list has a single description (it used to show two at once)."""
    from jarvis.core.ui import tooltip
    made = []
    real = tooltip.Tip.__init__

    def counting(self, w, text):
        real(self, w, text)
        made.append(text)
    monkeypatch.setattr(tooltip.Tip, "__init__", counting)
    g = make(monkeypatch)
    try:
        for f in eg.FEATURES:
            assert sum(1 for t in made if t.startswith(f.tip)) == 1, f.key
    finally:
        g.close()
