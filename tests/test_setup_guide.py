"""First-time setup guide (jarvis/core/ui/setup_guide.py)."""
import pytest

from jarvis.core import config, providers, secrets
from jarvis.core.ui import setup_guide as sg

GOOD_GEMINI = "AIza" + "x" * 35


def base():
    return {**config.DEFAULTS, "providers": [dict(providers.GEMINI_ENTRY)]}


def test_step_problems():
    assert sg.step_problem(1, {"user_title": " "})
    assert sg.step_problem(1, {"user_title": "sir"}) is None
    assert sg.step_problem(2, {"ai": "gemini", "key": ""})
    assert sg.step_problem(2, {"ai": "gemini", "key": GOOD_GEMINI}) is None
    assert sg.step_problem(2, {"ai": "openai", "key": "", "model": "gpt"})          # no key
    assert sg.step_problem(2, {"ai": "openai", "key": "sk-abc", "model": ""})        # no model
    assert sg.step_problem(2, {"ai": "openai", "key": "sk-abc", "model": "gpt-x"}) is None
    assert sg.step_problem(2, {"ai": "ollama", "key": "", "model": "llama3"}) is None  # Ollama needs no key
    assert sg.step_problem(3, {}) is None and sg.step_problem(4, {}) is None


def test_gemini_choice_keeps_gemini_first():
    cfg, pid = sg.apply_choices(base(), {"ai": "gemini", "user_title": " Eli ", "personality": "casual",
                                         "reply_mode": "text", "mic_device": "(Windows default)",
                                         "home_city": "Leeds", "start_with_windows": True})
    assert pid == "gemini"
    assert cfg["providers"][0]["kind"] == "gemini" and cfg["providers"][0]["enabled"]
    assert cfg["user_title"] == "Eli" and cfg["personality"] == "casual" and cfg["reply_mode"] == "text"
    assert cfg["mic_device"] == "" and cfg["home_city"] == "Leeds" and cfg["start_with_windows"] is True


def test_other_ai_goes_first_and_gemini_is_not_required():
    b = base()
    cfg, pid = sg.apply_choices(b, {"ai": "anthropic", "model": "claude-x"})
    assert pid == "anthropic"
    first = cfg["providers"][0]
    assert first["preset"] == "anthropic" and first["kind"] == "anthropic" and first["models"] == ["claude-x"]
    assert first["enabled"] and any(e["kind"] == "gemini" for e in cfg["providers"])
    assert b["providers"] == [providers.GEMINI_ENTRY]                      # the input cfg is untouched
    # Running it again reuses the same entry instead of adding a second one
    cfg2, pid2 = sg.apply_choices(cfg, {"ai": "anthropic", "model": "claude-y"})
    assert pid2 == "anthropic" and [e["preset"] for e in cfg2["providers"] if e.get("preset")] == ["anthropic"]
    assert cfg2["providers"][0]["models"][0] == "claude-y"


def test_bad_choices_are_ignored():
    cfg, _ = sg.apply_choices(base(), {"personality": "pirate", "reply_mode": "smoke"})
    assert cfg["personality"] == config.DEFAULTS["personality"]
    assert cfg["reply_mode"] == config.DEFAULTS["reply_mode"]


def test_every_offered_ai_exists_and_ollama_says_what_hardware_it_needs():
    for key in sg.OTHER_AIS:
        assert key in providers.PRESETS
    assert "graphics card" in sg.AI_NOTES["ollama"]


def make(monkeypatch, hooks=None):
    store = {}
    monkeypatch.setattr(secrets, "set_api_key", lambda k: store.__setitem__("gemini", k))
    monkeypatch.setattr(secrets, "set_provider_key", lambda pid, k: store.__setitem__(pid, k))
    try:
        g = sg.SetupGuide(None, base(), hooks or {}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    return g, store


def test_window_walks_through_with_gemini(monkeypatch):
    applied = []
    g, store = make(monkeypatch, {"apply": applied.append, "test_key": lambda k: (True, "Google accepted it.")})
    try:
        assert g.step == 1 and g.next_btn.cget("text") == "Next"
        g.next()
        assert g.step == 2
        g.next()                                            # no key yet: stays, says why
        assert g.step == 2 and "key" in g.problem.cget("text")
        g.key_entry.insert(0, GOOD_GEMINI)
        g.next(); g.next()
        assert g.step == 4 and g.next_btn.cget("text") == "Finish"
        g.city_var.set("Leeds")
        g.next()
        assert g.done and applied and applied[0]["home_city"] == "Leeds"
        assert store == {"gemini": GOOD_GEMINI}
        assert config.load()["home_city"] == "Leeds"
    finally:
        g.close()


def test_window_switches_to_another_ai(monkeypatch):
    g, store = make(monkeypatch)
    try:
        g.next()
        assert not g.model_row.winfo_manager()              # Gemini: no model box
        g._toggle_ai()
        assert g.ch["ai"] == sg.OTHER_AIS[0] and g.model_row.winfo_manager()
        assert "Gemini" in g.switch_btn.cget("text")
        g.ai_var.set(sg.ai_label("ollama"))
        g._pick_ai("ollama")
        assert not g.key_entry.winfo_manager()              # Ollama: no key box
        g._tested(True, "ok", ["llama3", "qwen"])
        assert g.model_var.get() == "llama3"
        g.next(); g.next(); g.next()
        assert g.done
        cfg = config.load()
        assert cfg["providers"][0]["preset"] == "ollama" and cfg["providers"][0]["models"] == ["llama3"]
        assert store == {}
        g2, _ = make(monkeypatch)
        g2.next(); g2._toggle_ai(); g2._toggle_ai()          # and back to Gemini
        assert g2.ch["ai"] == "gemini" and not g2.model_row.winfo_manager()
        g2.close()
    finally:
        g.close()


def test_set_up_later_opens_settings(monkeypatch):
    opened = []
    g, _ = make(monkeypatch, {"open_settings": lambda: opened.append(1)})
    g.later()
    assert opened == [1]
