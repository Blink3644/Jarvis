import pytest

from jarvis.core import config, secrets
from jarvis.core.ui import settings_window as sw


def test_parse_helpers():
    assert sw.parse_list("a, b\nc,, a") == ["a", "b", "c"]
    assert sw.parse_pairs([("Browser ", " Chrome"), ("", "x"), ("y", "")]) == {"browser": "Chrome"}
    assert sw.parse_args_text("level=40, name=chrome") == ({"level": 40, "name": "chrome"}, None)
    assert sw.parse_args_text('{"a": 1}') == ({"a": 1}, None)
    assert sw.parse_args_text("oops")[1]
    assert sw.parse_args_text("") == ({}, None)


def test_build_cfg_valid_and_base_untouched():
    base = dict(config.DEFAULTS)
    form = {"wake_sensitivity": "0.7", "followup_seconds": "8", "personality": "casual",
            "daily_limits": {"gemini-3.8-flash": "300"}, "app_aliases": [("web", "Chrome")],
            "theme": "minimal", "start_with_windows": True, "mic_device": ""}
    cfg, errors = sw.build_cfg(base, form)
    assert errors == []
    assert cfg["wake_sensitivity"] == 0.7 and cfg["personality"] == "casual"
    assert cfg["daily_limits"]["gemini-3.8-flash"] == 300
    assert cfg["daily_limits"]["gemini-3.5-flash-lite"] == 1000
    assert cfg["app_aliases"] == {"web": "Chrome"} and cfg["start_with_windows"] is True
    assert base["wake_sensitivity"] == 0.5


@pytest.mark.parametrize("form", [
    {"wake_sensitivity": "2"}, {"wake_sensitivity": "abc"}, {"followup_seconds": "-1"},
    {"personality": "pirate"}, {"model_main": " "}, {"daily_limits": {"m": "x"}},
    {"listen_default_s": "50", "listen_max_s": "20"},
])
def test_build_cfg_rejects(form):
    _, errors = sw.build_cfg(dict(config.DEFAULTS), form)
    assert errors


def test_mask_and_usage():
    assert "1234" in sw.mask_key("abcd1234") and "abcd" not in sw.mask_key("abcd1234")
    assert sw.mask_key(None).startswith("No key")
    assert sw.format_usage([("m", 50, 100)]) == ["m: 50 of 100 today (50%)"]


def test_window_smoke(monkeypatch):
    store = {}
    monkeypatch.setattr(secrets, "get_api_key", lambda: store.get("k"))
    monkeypatch.setattr(secrets, "set_api_key", lambda k: store.__setitem__("k", k))
    try:
        win = sw.SettingsWindow(None, dict(config.DEFAULTS), {"mic_level": lambda: 0.3}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        form = win.collect_form()
        cfg, errors = sw.build_cfg(dict(config.DEFAULTS), form)
        assert errors == []
        for k in ("personality", "reply_mode", "history_mode", "auto_look", "model_main", "wake_sensitivity",
                  "theme", "startup_greeting", "mic_device", "tts_voice"):
            assert cfg[k] == {**config.DEFAULTS, **sw.NEW_DEFAULTS}[k], k
        applied = []
        win.h._h["apply"] = applied.append
        win.save()
        assert win.result is not None and applied
        assert config.load()["theme"] == "hud"
    finally:
        win.close()


def test_move_item_for_provider_order():
    assert sw.move_item(["a", "b", "c"], 2, -1) == ["a", "c", "b"]
    assert sw.move_item(["a", "b"], 0, -1) == ["a", "b"]
    assert sw.move_item(["a", "b"], 1, 1) == ["a", "b"]


def test_build_cfg_live_mode():
    assert config.DEFAULTS["live_mode"] is False            # Live is off by default
    cfg, errors = sw.build_cfg(dict(config.DEFAULTS), {"live_mode": True, "live_model": " ",
                                                       "live_idle_seconds": "30"})
    assert errors == [] and cfg["live_mode"] is True
    assert cfg["live_model"] == "gemini-3.8-live" and cfg["live_idle_seconds"] == 30
    _, errors = sw.build_cfg(dict(config.DEFAULTS), {"live_idle_seconds": "1"})
    assert errors


@pytest.mark.parametrize("name", ["gemini-3.8-live", "gemini-3.1-flash-live-preview",
                                  "gemini-2.5-flash-native-audio-preview", "Gemini-Live-2.0"])
def test_live_only_models_rejected_as_normal_models(name):
    # A Live model in the normal model box gave "404 not found" on every request (real log, 2026-11-17).
    assert sw.is_live_only_model(name)
    for key in ("model_main", "model_fallback"):
        _, errors = sw.build_cfg(dict(config.DEFAULTS), {key: name})
        assert errors and "Live model box" in errors[0]
    cfg, errors = sw.build_cfg(dict(config.DEFAULTS), {"live_model": name})
    assert errors == [] and cfg["live_model"] == name


@pytest.mark.parametrize("name", ["gemini-3.8-flash", "gemini-3.5-flash-lite", "deliverance-7b", "olive-model"])
def test_normal_models_not_mistaken_for_live(name):
    assert not sw.is_live_only_model(name)


def test_window_shows_found_update(monkeypatch):
    from jarvis.core import updater
    info = updater.UpdateInfo("9.9.9", "Better wake word.", "https://x", None, None, "https://p")
    monkeypatch.setattr(updater, "why_cant_update", lambda folder=None: None)
    try:
        win = sw.SettingsWindow(None, dict(config.DEFAULTS), {"update_info": lambda: info}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        assert "9.9.9 is available" in win.upd_label.cget("text")
        assert win.upd_btn.cget("state") == "normal" and win.upd_btn.cget("text") == "Update to 9.9.9"
    finally:
        win.close()


def test_knows_tab_lists_edits_deletes_and_forgets(monkeypatch):
    from jarvis.pc import profile
    profile.add_facts(["The user's dog is called Max.", "The user plays chess on Sundays."])
    hooks = {"profile_facts": profile.load_facts, "profile_update": profile.update_fact,
             "profile_delete": profile.delete_fact, "profile_forget_all": profile.forget_all}
    try:
        win = sw.SettingsWindow(None, dict(config.DEFAULTS), hooks, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        assert "OFF" in win.knows_state.cget("text") and "switch above" in win.knows_state.cget("text")
        win.vars["learn_about_me"].set(True)                 # follows the Learn about me tick box
        assert "ON" in win.knows_state.cget("text")
        assert len(win.knows_frame.winfo_children()) == 2
        fid = profile.load_facts()[0]["id"]
        win._knows_edit(fid, type("V", (), {"get": lambda self: "The user's dog is called Rex."})())
        assert profile.load_facts()[0]["text"] == "The user's dog is called Rex."
        win._knows_edit(fid, type("V", (), {"get": lambda self: "my password is hunter2!"})())
        assert "password" in win.status.cget("text") and profile.load_facts()[0]["text"].endswith("Rex.")
        win._knows_delete(fid)
        assert len(profile.load_facts()) == 1 and len(win.knows_frame.winfo_children()) == 1
        monkeypatch.setattr(win, "_ask_yes", lambda *a: False)     # "Are you sure?" -> No keeps them
        win._knows_forget_all()
        assert len(profile.load_facts()) == 1
        monkeypatch.setattr(win, "_ask_yes", lambda *a: True)
        win._knows_forget_all()
        assert profile.load_facts() == [] and win.knows_forget_btn.cget("state") == "disabled"
    finally:
        win.close()


def test_knows_tab_without_hooks(monkeypatch):
    try:
        win = sw.SettingsWindow(None, dict(config.DEFAULTS), {}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        assert win.knows_forget_btn.cget("state") == "disabled"
    finally:
        win.close()


def test_knows_tab_shows_and_changes_a_facts_game():
    from jarvis.pc import profile
    profile.add_facts(["The user's dog is called Max.", ("The user is doing a strength build.", "Elden Ring")])
    hooks = {"profile_facts": profile.load_facts, "profile_update": profile.update_fact}
    try:
        win = sw.SettingsWindow(None, dict(config.DEFAULTS), hooks, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        rows = win.knows_frame.winfo_children()
        boxes = [w for r in rows for w in r.winfo_children() if w.__class__.__name__ == "CTkComboBox"]
        assert [b.get() for b in boxes] == ["All games", "Elden Ring"]    # general first, then by game
        v = lambda s: type("V", (), {"get": lambda self: s})()           # noqa: E731
        fid = [f for f in profile.load_facts() if f.get("game")][0]["id"]
        win._knows_edit(fid, v("The user is doing a strength build."), v("Elden Ring Nightreign"))
        assert profile.load_facts()[1]["game"] == "Elden Ring Nightreign"
        win._knows_edit(fid, v("The user is doing a strength build."), v("All games"))
        assert "game" not in profile.load_facts()[1]
    finally:
        win.close()


# Every setting the old 10-tab window had (form keys); the sidebar layout must keep all of them.
OLD_FORM_KEYS = {
    "auto_look", "calendar_enabled", "clickup_enabled", "followup_seconds", "history_mode", "home_city",
    "keep_debug_clips", "learn_about_me", "listen_default_s", "listen_max_s", "live_idle_seconds", "live_mode",
    "live_model", "model_fallback", "model_main", "obs_port", "personality", "ptt_enabled", "ptt_key",
    "reply_mode", "smart_tools", "spotify_client_id", "start_with_windows", "startup_greeting",
    "stop_word_enabled", "stt_gpu", "theme", "user_title", "wake_enabled", "mic_device", "speaker_device",
    "wake_sensitivity", "wake_model", "tts_voice", "stt_model", "daily_limits", "app_aliases", "game_list",
    "never_screenshot", "virtual_inputs", "clickup_team_id",
}


def test_find_settings():
    index = [("General", "General"), ("General", "Personality"), ("Voice", "Wake word sensitivity"),
             ("Screen & audio", "Let Jarvis look at your screen"), ("Voice", "Wake word on")]
    assert sw.find_settings(index, "") == [] and sw.find_settings(index, "   ") == []
    assert sw.find_settings(index, "WAKE") == [("Voice", "Wake word sensitivity"), ("Voice", "Wake word on")]
    assert sw.find_settings(index, "word sens") == [("Voice", "Wake word sensitivity")]   # every word must match
    assert sw.find_settings(index, "screen")[0][0] == "Screen & audio"
    assert sw.find_settings(index, "pirate") == []


def test_help_texts_cover_the_confusing_options():
    for key in ("auto_look", "smart_tools", "history_mode", "learn_about_me", "wake_sensitivity", "live_mode",
                "stt_gpu", "virtual_mics"):
        assert len(sw.HELP_TEXTS[key]) > 40, key
    assert sw.PAGES[-1] in sw.PLACEHOLDER_PAGES                     # Minecraft placeholder is last


def test_sidebar_keeps_every_setting_and_search_jumps(monkeypatch):
    try:
        win = sw.SettingsWindow(None, dict(config.DEFAULTS), {}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        assert set(win.pages) == set(sw.PAGES) and win.page == "General"
        missing = OLD_FORM_KEYS - set(win.collect_form())
        assert not missing, missing
        win.search_var.set("screenshot")                             # never-screenshot list
        assert win.page == "Screen & audio" and "match" in win.search_info.cget("text")
        assert win._lit                                               # matching labels lit up
        win.search_var.set("sensitivity")
        assert win.page == "Voice" and win._on_voice_tab
        win.search_var.set("")
        assert win._lit == [] and win.search_info.cget("text") == ""
        win.search_var.set("zzzz")
        assert win.search_info.cget("text") == "Nothing found" and win.page == "Voice"
        shown = []
        monkeypatch.setattr(win, "_show_help", shown.append)
        helps = [b for page in win.pages.values() for b in _all_widgets(page)
                 if b.__class__.__name__ == "CTkButton" and b.cget("text") == "?"]
        assert len(helps) == len(sw.QUESTION_BUTTONS)     # the rest became hover descriptions
        win.show_page("General")
        assert not win._on_voice_tab
    finally:
        win.close()


def _all_widgets(w):
    for c in w.winfo_children():
        yield c
        yield from _all_widgets(c)


def test_hardware_notes_name_the_hardware():
    """Owner's rule: an option that needs specific hardware says which, next to the setting."""
    notes = sw.HARDWARE_NOTES
    for key, text in notes.items():
        assert text.startswith("Hardware: "), key
    for key in ("stt_gpu", "ollama"):                       # these need a graphics card: name the brands
        assert "graphics card" in notes[key]
        assert "AMD" in notes[key] and "NVIDIA" in notes[key], key
    assert "CUDA is not" in notes["stt_gpu"]                 # owner's PC has an AMD card (no CUDA)
    for key in ("stt_model", "wake_word", "theme"):         # run on any PC: say so
        assert "no graphics card" in notes[key].lower(), key
    assert len(sw.HARDWARE_SUMMARY) >= 3 and all(len(row) == 2 for row in sw.HARDWARE_SUMMARY)


def test_hardware_notes_are_shown_and_searchable():
    try:
        win = sw.SettingsWindow(None, dict(config.DEFAULTS), {}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        shown = {text for _, text in win.search_index}
        for key in ("stt_gpu", "stt_model", "wake_word", "live_mode", "providers", "theme", "auto_look",
                    "listen", "obs"):
            assert sw.HARDWARE_NOTES[key] in shown, key
        win.search_var.set("directx")
        assert win.page == "Voice"
    finally:
        win.close()


def test_hover_descriptions(monkeypatch):
    monkeypatch.setattr(secrets, "get_api_key", lambda: None)
    try:
        win = sw.SettingsWindow(None, dict(config.DEFAULTS), {}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        hovers = win.hovers
        assert len(hovers) >= 30
        assert hovers["Personality"] == sw.HOVER["personality"]
        assert any("Hey Jarvis" in t for t in hovers.values())
        # short help texts are hover-only now; the long list-style ones keep their "?" button too
        assert sw.QUESTION_BUTTONS <= set(sw.HELP_TEXTS)
        for key in sw.HELP_TEXTS:
            assert sw.HELP_TEXTS[key] in hovers.values() or key not in (
                "smart_tools", "learn_about_me", "live_mode", "stt_gpu"), key
    finally:
        win.close()


def test_hover_texts_are_short_plain_lines():
    for key, text in sw.HOVER.items():
        assert 10 < len(text) < 260, key


def test_sidebar_groups():
    names = [n for _, ns in sw.PAGE_GROUPS for n in ns]
    assert names == sw.PAGES and len(set(names)) == len(names)          # each page listed once
    assert set(sw.PAGE_INFO) == set(sw.PAGES)                           # every page has its one-line info
    assert "AI" in sw.PAGES and not {"AI & usage", "AI providers", "Notes"} & set(sw.PAGES)


def test_gemini_key_and_models_on_the_ai_page(monkeypatch):
    try:
        win = sw.SettingsWindow(None, dict(config.DEFAULTS), {}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        pages = {p for p, _ in win.search_index}
        on = lambda text: {p for p, t in win.search_index if t == text}
        assert on("Main model") == {"AI"} and on("Google Gemini API key") == {"AI"}
        assert on("Today's free requests") == {"AI"}
        assert on("Notes") == {"Memory & privacy"} and "Look" in pages
        win.vars["model_main"].set("my-model")
        win.key_entry.insert(0, "typed-key")
        win._prov_move(0, 1)                     # redraw the list: typed things survive
        assert win.vars["model_main"].get() == "my-model" and win.key_entry.get() == "typed-key"
        assert win.collect_form()["model_main"] == "my-model"
    finally:
        win.close()


def test_minimize_to_tray(monkeypatch):
    cfg, errors = sw.build_cfg(dict(config.DEFAULTS), {"minimize_to_tray": True})
    assert not errors and cfg["minimize_to_tray"] is True
    assert config.DEFAULTS["minimize_to_tray"] is False                  # off unless the user turns it on
    try:
        win = sw.SettingsWindow(None, dict(config.DEFAULTS), {}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        assert "minimize_to_tray" in win.collect_form()
        hidden = []
        monkeypatch.setattr(win.win, "state", lambda *a: "iconic")
        monkeypatch.setattr(win.win, "after", lambda ms, fn: hidden.append(fn))
        ev = type("E", (), {"widget": win.win})()
        win._on_unmap(ev)
        assert hidden == []                                              # setting off: stays in the taskbar
        win.cfg["minimize_to_tray"] = True
        win._on_unmap(type("E", (), {"widget": object()})())             # a child widget hiding: ignored
        assert hidden == []
        win._on_unmap(ev)
        assert hidden == [win.win.withdraw]                              # minimized: hidden in the tray
    finally:
        win.close()


def test_gemini_placeholder_is_not_saved(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    groq = {"id": "groq", "kind": "openai", "preset": "groq", "name": "Groq", "enabled": True, "models": ["m"],
            "base_url": "https://example.com/v1"}
    try:
        win = sw.SettingsWindow(None, {**config.DEFAULTS, "providers": [groq]}, {}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        assert [e["id"] for e in win.prov_list] == ["groq", "gemini"]   # a card to hold the Gemini key box
        win.save()
        assert [e["id"] for e in win.result["providers"]] == ["groq"]  # switched off: not written to config
        win.prov_list[1]["enabled"] = True
        win._prov_draw()
        win.save()
        saved = win.result["providers"]
        assert [e["id"] for e in saved] == ["groq", "gemini"] and "placeholder" not in saved[1]
    finally:
        win.close()


def test_theme_change_swaps_in_one_go(monkeypatch):
    """Manual test 2 step 7: changing this window's theme was slow to watch, because all 12 pages were
    destroyed and rebuilt on the visible window. Now the new look is built off-screen with only the page
    you're on, swapped in at once, and the other pages are filled in afterwards."""
    monkeypatch.setattr(secrets, "get_api_key", lambda: None)
    try:
        win = sw.SettingsWindow(None, dict(config.DEFAULTS), {}, hidden=True)
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    try:
        keys_before = set(win.vars)
        index_before = list(win.search_index)
        old_shell = win.shell
        win.show_page("Look")
        win.cfg["settings_theme"] = "tactical"
        win.restyle()
        assert win.page == "Look" and win.look == "tactical"
        assert not old_shell.winfo_exists()                 # old look gone in the same step
        assert win._pending                                 # other pages not built yet...
        assert "Look" not in win._pending and "Voice" in win._pending
        win.show_page("Voice")                              # ...but a page you click is built straight away
        assert "Voice" not in win._pending and win.page == "Voice"
        form = win.collect_form()                           # Save needs every page: builds the rest
        assert not win._pending and set(win.vars) == keys_before
        assert sw.build_cfg(dict(config.DEFAULTS), form)[1] == []
        assert win.search_index == index_before             # search sees every page, in sidebar order
        win.cfg["settings_theme"] = "standard"
        win.restyle()
        win.search_var.set("screenshot")                    # search builds the rest too
        assert not win._pending and win.page == "Screen & audio"
    finally:
        win.close()


def test_long_labels_wrap_to_the_room_they_have():
    """Self-check found text cut off (e.g. the Spotify Client ID caption): fixed wrap widths were wider than
    the space left in some themes. autowrap() makes labels wrap at the width they really get."""
    try:
        import customtkinter as ctk
        root = ctk.CTk()
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")
    from jarvis.core.ui import screens_check
    try:
        root.geometry("420x300")
        box = ctk.CTkFrame(root)
        box.pack(fill="both", expand=True, padx=20)
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=8)
        ctk.CTkEntry(row, width=200).pack(side="right")
        cap = ctk.CTkLabel(row, text="Your own Spotify Client ID (optional; leave empty to use the built-in one)",
                           anchor="w", justify="left", wraplength=380)
        cap.pack(side="left", fill="x", expand=True)
        note = ctk.CTkLabel(box, text="Jarvis asks the top service first. When it runs out or fails, it moves "
                                      "down the list and goes back up when the top one works again.",
                            anchor="w", justify="left", wraplength=660)
        note.pack(anchor="w", padx=12)
        sw.autowrap(box)
        for _ in range(5):
            root.update()
        assert screens_check.find_cut_off("test", box) == []
        assert cap.cget("wraplength") < 380 and note.cget("wraplength") < 660
    finally:
        root.destroy()


def test_voice_volume_in_build_cfg():
    cfg, errors = sw.build_cfg(dict(config.DEFAULTS), {"voice_volume": 42.4})
    assert errors == [] and cfg["voice_volume"] == 42
    cfg, _ = sw.build_cfg(dict(config.DEFAULTS), {"voice_volume": 300})
    assert cfg["voice_volume"] == 100


def test_voice_volume_slider_is_live_and_follows_voice_commands(monkeypatch):
    live = {"v": 80}
    calls = []

    def set_vol(p, done):
        live["v"] = p
        calls.append((p, done))
    hooks = {"voice_volume": lambda: live["v"], "set_voice_volume": set_vol, "mic_level": lambda: 0.0}
    try:
        win = sw.SettingsWindow(None, {**config.DEFAULTS, "voice_volume": 80}, hooks, hidden=True)
    except Exception as e:
        pytest.skip(f"Tk unavailable: {e}")
    try:
        assert win.vars["voice_volume"].get() == 80 and win.volume_label.cget("text") == "80 %"
        assert "Jarvis's voice volume" in " ".join(t for _, t in win.search_index)
        win._volume_moved(35)                        # dragging: heard at once, saved on release
        assert calls[-1] == (35, False) and win.volume_label.cget("text") == "35 %"
        win._volume_released()
        assert calls[-1] == (35, True)
        live["v"] = 55                               # "Jarvis, your voice to 55" while the page is open
        win.show_page("Voice")
        win._poll_meter()
        assert win.vars["voice_volume"].get() == 55 and win.volume_label.cget("text") == "55 %"
        live["v"] = 20                               # changed again by voice while on another page
        win.show_page("General")
        applied = []
        win.h._h["apply"] = applied.append
        win.save()                                   # Save keeps the voice change, not the old slider spot
        assert applied[-1]["voice_volume"] == 20
    finally:
        win.close()
