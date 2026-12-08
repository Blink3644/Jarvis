from types import SimpleNamespace as NS

import pytest

from jarvis.core import config, presets
from jarvis.core.ui import settings_window as sw


def test_built_ins_only_use_preset_keys_and_pass_settings_checks():
    for p in presets.BUILT_IN:
        assert set(p.settings) <= set(presets.KEYS), p.id
        cfg, errors = sw.build_cfg(dict(config.DEFAULTS), dict(p.settings))
        assert errors == [], (p.id, errors)
        for k, v in p.settings.items():
            assert cfg[k] == v, (p.id, k)


def test_every_preset_says_what_hardware_it_needs():
    for p in presets.BUILT_IN:
        assert p.hardware
        assert ("graphics card" in p.hardware.lower()) and (p.gpu == p.hardware.startswith("Needs"))
    assert presets.BY_ID["best"].gpu and not presets.BY_ID["gaming"].settings["stt_gpu"]


def test_presets_never_touch_safety_or_personal_settings():
    blocked = {"never_screenshot", "allowed_virtual_mics", "providers", "mic_device", "speaker_device",
               "tts_voice", "personality", "user_title", "model_main", "model_fallback", "wake_enabled",
               "ptt_enabled", "ptt_key"}
    assert not blocked & set(presets.KEYS)
    assert set(presets.NAMES) == set(presets.KEYS)


def test_default_preset_is_the_starting_settings():
    assert presets.BY_ID["default"].settings == {k: config.DEFAULTS[k] for k in presets.KEYS}


def test_changes_lists_only_what_differs_in_order():
    now = {k: config.DEFAULTS[k] for k in presets.KEYS} | {"stt_gpu": True}
    ch = presets.changes(presets.BY_ID["gaming"].settings, now)
    assert ch == [("stt_gpu", True, False), ("reply_mode", "both", "spoken")]
    assert presets.needs_restart(ch)
    assert presets.changes(presets.BY_ID["default"].settings, {k: config.DEFAULTS[k] for k in presets.KEYS}) == []
    assert not presets.needs_restart([("reply_mode", "both", "spoken")])


@pytest.mark.parametrize("pc, want", [
    (NS(gpu=NS(vram_gb=20), ram_gb=32, threads=24), "best"),
    (NS(gpu=NS(vram_gb=4), ram_gb=16, threads=12), "default"),
    (NS(gpu=None, ram_gb=16, threads=12), "default"),
    (NS(gpu=None, ram_gb=6, threads=8), "light"),
    (NS(gpu=None, ram_gb=16, threads=4), "light"),
    (NS(gpu=None, ram_gb=0, threads=0), None),
])
def test_suggest(pc, want):
    assert presets.suggest(pc) == want


def test_suggest_without_hardware_check_is_none(monkeypatch):
    # The PC check (jarvis.core.hardware) is optional: if it can't be imported, there's no suggestion.
    import sys
    import jarvis.core as core
    monkeypatch.delattr(core, "hardware", raising=False)
    monkeypatch.setitem(sys.modules, "jarvis.core.hardware", None)
    assert presets.suggest() is None


def test_suggest_is_none_when_hardware_check_fails(monkeypatch):
    from jarvis.core import hardware

    def broken():
        raise OSError("no WMI")
    monkeypatch.setattr(hardware, "this_pc", broken)
    assert presets.suggest() is None


def test_user_presets_round_trip_and_filtering():
    assert presets.load_user() == {}
    assert presets.save_user("  Streaming ", {"reply_mode": "text", "providers": ["x"], "auto_look": "ask"}) is None
    assert presets.load_user() == {"Streaming": {"reply_mode": "text", "auto_look": "ask"}}
    assert presets.save_user("Streaming", {"reply_mode": "both"}) is None          # replaces
    assert presets.load_user()["Streaming"] == {"reply_mode": "both"}
    presets.delete_user("Streaming")
    assert presets.load_user() == {}


def test_user_preset_name_rules():
    assert presets.save_user("   ", {}) and presets.save_user("gaming", {})
    long = "x" * 80
    assert presets.save_user(long, {}) is None
    assert list(presets.load_user()) == ["x" * presets.NAME_LIMIT]
    for i in range(presets.MAX_USER - 1):
        assert presets.save_user(f"p{i}", {}) is None
    assert "up to" in presets.save_user("one too many", {})


def test_broken_presets_file_is_ignored(jarvis_home):
    (jarvis_home / "presets.json").write_text("{not json", encoding="utf-8")
    assert presets.load_user() == {}
    (jarvis_home / "presets.json").write_text('{"A": {"theme": "minimal", "evil": 1}, "B": 5}', encoding="utf-8")
    assert presets.load_user() == {"A": {"theme": "minimal"}}


def _texts(frame):
    return [w.cget("text") for w in frame.winfo_children() if type(w).__name__ == "CTkLabel"]


def test_window_preset_fills_form_and_lists_changes(monkeypatch):
    from jarvis.core import secrets
    monkeypatch.setattr(secrets, "get_api_key", lambda: None)
    monkeypatch.setattr(presets, "suggest", lambda pc=None: "best")
    presets.save_user("Streaming", {"reply_mode": "text"})
    cfg = dict(config.DEFAULTS) | {"stt_gpu": True}
    try:
        win = sw.SettingsWindow(None, cfg, {"mic_level": lambda: 0.0}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        assert set(win._preset_cards) == set(presets.BY_ID)
        gaming = presets.BY_ID["gaming"]
        win._pick_preset(gaming.id, gaming.name, gaming.settings)
        form = win.collect_form()
        built, errors = sw.build_cfg(cfg, form)
        assert errors == []
        assert built["reply_mode"] == "spoken" and built["stt_gpu"] is False and built["auto_look"] == "games"
        assert built["personality"] == cfg["personality"]            # untouched
        assert any("changes 2 settings" in t for t in _texts(win.preset_changes))
        win._pick_preset(gaming.id, gaming.name, gaming.settings)   # again: nothing left to change
        assert any("already using" in t for t in _texts(win.preset_changes))
        assert win._preset_now()["reply_mode"] == "spoken"
        win._pick_preset("user:Streaming", "Streaming", presets.load_user()["Streaming"])
        assert win.collect_form()["reply_mode"] == "text"
        assert any("search" not in t and "Preset" in t for _, t in win.search_index)
    finally:
        win.close()
