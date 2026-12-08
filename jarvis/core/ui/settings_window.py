"""Settings window (Stage A4): a sidebar of pages (see PAGES) with a search box on top, and small "?"
buttons that explain the confusing options (texts in HELP_TEXTS).

Form logic (parsing/validation) is in plain functions at the top so it can be tested
without a screen. The widgets are below.

`hooks` is a dict or an object with optional callables (missing = control disabled):
    test_key(key) -> (ok, message)
    test_wake() -> None               (app starts a 10 s test; call window.wake_result(text))
    mic_level() -> float 0..1         (polled every 100 ms while the Voice page is shown)
    reopen_mic() -> None              (called after the mic choice is saved and changed)
    apply(cfg) -> None                (called after Save)
    clear_history() -> None
    check_usage() -> list[(model, used, limit)]
    tool_names() -> list[str]         (for the routine step editor)
    update_info() -> UpdateInfo|None  (an update the startup check already found)
    install_update(folder) -> None    (app starts update.ps1 on the verified download and quits)
    open_extras() -> None             (the extra features guide; the app closes this window first)
    self_check_env() -> selfcheck.Env (the running Jarvis's settings, voice and link, for "Run self-check")
    voice_volume() -> int             (Jarvis's voice volume now; a voice command may have changed it)
    set_voice_volume(percent, done)   (slider moved: heard at once; done=True on release saves it)
    set_panel_size(percent, done)     (Look > Size slider moved: the pop-up shows at that size; done=True saves it)
"""
import copy
import json
import logging
import os
import re
import threading

from .. import config, hardware, local_brain, paths, presets, providers, secrets
from ..voice import volume
from . import style
from jarvis.pc.timers import parse_clock
from .looks import LABELS as LOOK_LABELS
from . import settings_themes
from .tooltip import tip

log = logging.getLogger(__name__)

NEW_DEFAULTS = {
    "start_with_windows": False,
    "minimize_to_tray": False,
    "startup_greeting": "simple",     # off | simple | brief
    "theme": "hud",                   # hud | minimal
    "orb_side": "left",               # left | right
    "settings_theme": "standard",     # settings_themes.LABELS
}

AUTO_LOOK_LABELS = {"ask": "Only when asked", "games": "In games only", "always": "Always"}
REPLY_LABELS = {"spoken": "Spoken", "text": "On-screen text", "both": "Both"}
PERSONALITY_LABELS = {"butler": "Butler", "casual": "Casual friend", "direct": "Straight to the point",
                      "jamaican": "Jamaican (light Patois)"}
HISTORY_LABELS = {"session": "Session only (forget when Jarvis closes)",
                  "log": "Save a readable log (Jarvis doesn't reuse it)",
                  "remember": "Remember recent conversations (sends more data to your AI services)"}
GREETING_LABELS = {"off": "Off", "simple": "Simple greeting", "brief": "Daily brief"}
ORB_SIDE_LABELS = {"left": "Left", "right": "Right"}
THEME_LABELS = dict(LOOK_LABELS)   # hud (Arc Reactor) | glass | tactical | waveform | orbit | neon | minimal
SETTINGS_THEME_LABELS = dict(settings_themes.LABELS)   # standard (default) | one per pop-up look
VOICES = ["en-GB-RyanNeural", "en-GB-ThomasNeural", "en-GB-SoniaNeural", "en-US-GuyNeural",
          "en-US-AriaNeural", "en-US-ChristopherNeural", "jamaican", "jamaican-gemini"]
DEFAULT_DEVICE = "(Windows default)"
ALL_GAMES = "All games"   # "What Jarvis knows": a fact that is not tied to one game

# Sidebar pages, in groups and in order. Each page has its own builder method (see SettingsWindow._build).
# A group's heading (or None for no heading) is shown above its pages in the sidebar.
PAGE_GROUPS = [
    ("Jarvis", ["General", "Look", "Voice", "AI", "Memory & privacy"]),
    ("What Jarvis can do", ["PC & games", "Screen & audio", "Routines", "Integrations", "Linked PCs"]),
    (None, ["About", "Minecraft"]),
]
PAGES = [name for _, names in PAGE_GROUPS for name in names]
PLACEHOLDER_PAGES = {"Minecraft"}       # not built yet: shown last and greyed out

# One line under each page's title.
PAGE_INFO = {
    "General": "Presets, what Jarvis calls you, how it replies, extra features, and what happens at startup.",
    "Look": "How the on-screen panel and this settings window look.",
    "Voice": "Your microphone and speaker, the wake word, push-to-talk and Jarvis's voice.",
    "AI": "Which AI services Jarvis uses, in what order, and how many free requests are left today.",
    "Memory & privacy": "What gets sent to your AI services, your notes, what Jarvis has learned about you, "
                        "and your chat history.",
    "PC & games": "Your weather city, app nicknames and extra games.",
    "Screen & audio": "When Jarvis may look at your screen or listen to what your PC is playing.",
    "Routines": "One phrase that runs several actions, like \"gaming mode\".",
    "Integrations": "Optional: Google Calendar, ClickUp, Spotify and OBS. Leave them off if you don't use them.",
    "Linked PCs": "Let Jarvis on your other PCs talk to this one.",
    "About": "Version, logs, updates and what your PC needs.",
    "Minecraft": "Minecraft mode isn't built yet. These options will switch on in a later version.",
}

# Plain-English help behind the small "?" buttons. Edit the wording here.
HELP_TEXTS = {
    "auto_look": "Lets Jarvis take a screenshot to help answer you.\n\n"
                 "- Only when asked: only when you say something like \"look at my screen\".\n"
                 "- In games only: also by itself while a game is open in front.\n"
                 "- Always: with every question. Your whole screen goes to your AI service each time.\n\n"
                 "Windows in the \"never take a screenshot\" list are never captured.",
    "smart_tools": "Jarvis has many skills (volume, apps, timers...). With this on, it tells the AI only about "
                   "the skills that fit your question. That uses fewer free requests and is faster.\n\n"
                   "If Jarvis ever says it can't do something it normally can, switch this off.",
    "history_mode": "What Jarvis does with your conversations:\n\n"
                    "- Session only: forgets everything when Jarvis closes. Most private.\n"
                    "- Save a readable log: writes a text file on this PC for you to read. Jarvis doesn't "
                    "use it again.\n"
                    "- Remember recent conversations: Jarvis re-reads recent chats so it can follow up "
                    "later. This sends more of your past words to your AI service.\n\n"
                    "\"Clear history\" deletes what is saved.",
    "learn_about_me": "When on, Jarvis notes lasting facts you tell it (your games, people, what you like) "
                      "and uses them later. Only your own words are used, never screen or web text.\n\n"
                      "You can see, change or delete every fact in the \"What Jarvis knows\" list below. "
                      "Say \"off the record\" to keep one thing out.",
    "wake_sensitivity": "How easily Jarvis hears its wake word.\n\n"
                        "- Lower: Jarvis wakes up less often by mistake, but you may have to repeat yourself.\n"
                        "- Higher: Jarvis hears you more easily, but may wake up from other voices or game sound.",
    "live_mode": "An experimental way to talk: your voice goes straight to Google Gemini and it answers in "
                 "real time, like a phone call. Needs a Google Gemini key. It uses more of your free "
                 "requests and works best with headphones. If it fails, Jarvis goes back to normal mode.",
    "stt_gpu": "Lets your graphics card turn your speech into text, using a bigger, more accurate model. "
               "Works with AMD, Intel and NVIDIA cards that support DirectX 12 (no CUDA needed), with about "
               "2 GB of free video memory. The first time downloads about 2 GB. Leave it off on a laptop or a "
               "weak graphics card. "
               "Restart Jarvis after changing it.",
    "virtual_mics": "Virtual inputs (like VB-Cable or Voicemeeter) are pretend microphones made by apps. "
                    "Only pick one if it carries just your own voice. If it also carries game, music or "
                    "Discord sound, Jarvis may hear itself or others and wake up by accident.",
}


# Hover descriptions: a short explanation that appears when the mouse rests on a setting's name or control.
# Keyed by setting name (or a short id passed as hover=). A setting with a HELP_TEXTS entry shows that text
# on hover; only the long, list-style ones keep a "?" button too (QUESTION_BUTTONS).
QUESTION_BUTTONS = {"auto_look", "history_mode", "wake_sensitivity"}
HOVER = {
    "user_title": "How Jarvis addresses you, for example sir, ma'am or your name.",
    "personality": "Changes Jarvis's tone only, never what it can do. Butler is polite with dry wit, Casual "
                   "friend is relaxed, Straight to the point keeps it short, Jamaican speaks light Patois.",
    "reply_mode": "Spoken: Jarvis talks. On-screen text: a small panel shows the answer. Both: it does both.",
    "theme": "The style of the small pop-up that shows when Jarvis listens, thinks and speaks. Click Preview "
             "to see it without saving.",
    "overlay_size": "Makes the whole pop-up bigger or smaller: text, orb and glow together, keeping its shape. "
                    "It shows while you drag, and stays sharp at every size.",
    "orb_side": "Puts the glowing orb on the left or right of the pop-up, in every look.",
    "settings_theme": "Colours and style of this settings window. Click Save to see it.",
    "startup_greeting": "What Jarvis says when it starts: nothing, a short hello, or a daily brief with the "
                        "weather and your day.",
    "start_with_windows": "Jarvis starts quietly in the tray when you sign in to Windows.",
    "minimize_to_tray": "When you minimize this window it hides in the tray (by the clock) instead of the "
                        "taskbar. Open it again from the tray icon: right-click > Open settings.",
    "morning_brief": "At the time below, Jarvis says the weather for your home city plus today's Calendar "
                     "events and ClickUp tasks (if set up), every day.",
    "morning_brief_time": "24-hour time like 07:30 for the morning brief.",
    "model_main": "The Google Gemini model Jarvis uses first. Change it only if Google renames its models.",
    "model_fallback": "A lighter Gemini model Jarvis switches to when the main one hits today's free limit.",
    "wake_enabled": "Listen for \"Hey Jarvis\" (or your own wake word) on your microphone, all the time, "
                    "even in fullscreen games.",
    "ptt_enabled": "Hold a key to talk to Jarvis instead of saying the wake word. Works in games too.",
    "ptt_key": "The key you hold to talk, for example ctrl_r (right Ctrl), alt_r or f8.",
    "followup_seconds": "After Jarvis answers, it keeps listening this long so you can ask a follow-up "
                        "without the wake word. 0 turns it off.",
    "stop_word_enabled": "Say \"stop\" while Jarvis is talking to cut it off.",
    "keep_debug_clips": "Keeps your last 20 voice commands as sound files on this PC, to help fix "
                        "mis-hearings. Off by default for privacy.",
    "live_model": "The Gemini Live model name. Only change it if Google renames it.",
    "live_idle_seconds": "Live mode closes after this many quiet seconds, to save your free requests.",
    "home_city": "Used when you ask about the weather without naming a place.",
    "listen_default_s": "How long Jarvis records PC audio when you say \"listen to this\" without a length.",
    "listen_max_s": "The longest Jarvis will ever record PC audio in one go (at most 120 seconds).",
    "listen_local": "For \"what did they just say?\" Jarvis writes out the speech on this PC and sends only the "
                    "words, so any AI service can answer and it saves your free Gemini requests. Questions about "
                    "the sound itself (\"what song is this?\") still send the recording to Gemini.",
    "local_brain": "Downloads a free AI that runs on this PC, puts it last in your list, and times one answer. "
                   "Jarvis only uses it when the services above it run out or the internet is down, and unloads "
                   "it after a quiet minute so games get their video memory back.",
    "calendar_enabled": "Lets Jarvis read and add events on your Google Calendar after you connect it below.",
    "calendar_headsup": "Jarvis says \"Heads up\" a few minutes before each calendar event.",
    "calendar_headsup_minutes": "How many minutes before an event the heads-up comes.",
    "clickup_enabled": "Lets Jarvis list and add ClickUp tasks after you connect it below.",
    "clickup_headsup": "Jarvis says \"Heads up\" before your ClickUp tasks are due.",
    "clickup_headsup_minutes": "How many minutes before a task is due the heads-up comes.",
    "obs_port": "The port in OBS > Tools > WebSocket Server Settings. Usually 4455.",
    "spotify_client_id": "Leave empty to use Jarvis's own Spotify app. Only fill it in if you made your own "
                         "app on Spotify's developer site.",
    "mic": "The only device Jarvis listens to. Game sound, music and Discord on other devices can't wake it.",
    "virtual_inputs": "Show pretend microphones made by apps like VB-Cable. Only for advanced setups.",
    "meter": "This bar moves when your microphone hears you. If it stays still, pick another mic.",
    "speaker": "Where Jarvis's voice plays.",
    "voice_volume": "How loud Jarvis talks (and its beeps). Your PC volume doesn't change. You can also say "
                    "\"speak up\", \"talk quieter\" or \"your voice to 40 percent\".",
    "voice": "Jarvis's voice. The en-GB ones are British. \"jamaican\" runs on this PC (no graphics card "
             "needed). \"jamaican-gemini\" sounds more natural but is online and uses your Gemini key's "
             "free voice limit.",
    "stt_model": "The speech-to-text model on your processor. base.en is quick, small.en is a bit more "
                 "accurate but about a second slower. No graphics card needed.",
    "wake_model": "Which phrase wakes Jarvis. \"Hey Jarvis\" is built in. Trained custom wake words show "
                  "here too.",
    "cu_list": "The ClickUp list where tasks you add by voice go.",
}


# Hardware needs, shown in a "Hardware:" line right under each setting (and summed up on the About page).
# Rule: any option that needs specific hardware (an AMD or NVIDIA card, or any graphics card) says so here,
# in plain words, next to the setting. Options that run fine on any PC say that too, so nobody has to guess.
# (The Jamaican voice note lives with that voice's own setting.)
HARDWARE_NOTES = {
    "stt_model": "Hardware: runs on your processor (CPU). No graphics card needed. small.en works the "
                 "processor harder than base.en.",
    "stt_gpu": "Hardware: needs a graphics card (GPU) that supports DirectX 12, with about 2 GB of free video "
               "memory. AMD, Intel and NVIDIA cards all work (it uses DirectML, so NVIDIA's CUDA is not "
               "needed). Without a suitable card Jarvis keeps using the normal processor speech.",
    "wake_word": "Hardware: the wake word runs on your processor (CPU). No graphics card needed. "
                 "Training a custom one also needs no graphics card: it runs on Google's computers.",
    "live_mode": "Hardware: none. Live mode runs on Google's computers and needs a steady internet connection.",
    "ollama": "Hardware: Ollama runs the AI on this PC, so it needs a strong PC. Best with a graphics card "
              "with 8 GB or more of video memory: an NVIDIA card, or an AMD Radeon card that Ollama "
              "supports (ollama.com lists which). Without one it runs on the processor and is very slow.",
    "local_brain": "Hardware: runs on this PC. Fast with a graphics card with 6 GB or more of video memory "
                   "(NVIDIA, or AMD Radeon RX 6800 or newer; other cards may work). Without one it runs on the "
                   "processor, much more slowly, and needs 8 GB of RAM or more.",
    "listen_local": "Hardware: any PC. Uses your graphics card if \"Use graphics card for speech\" is on "
                    "(AMD, Intel or NVIDIA), otherwise the processor.",
    "providers": "Hardware: online providers run on the company's own computers, so any PC works. The "
                 "exceptions are Ollama (local), and an \"Other\" address on your own PC: those run the AI on "
                 "this PC and need a strong graphics card.",
    "theme": "Hardware: every look runs on any PC, no graphics card needed. The moving parts use a little "
             "processor time, and only while Jarvis listens, thinks or speaks.",
    "settings_theme": "Hardware: any PC, no graphics card needed. It only changes how this window looks.",
    "auto_look": "Hardware: any PC. Games in exclusive fullscreen give a black picture; use borderless or windowed.",
    "listen": "Hardware: any speakers or headphones. Jarvis records what Windows plays, no Stereo Mix or extra "
              "cable needed.",
    "obs": "Hardware: any PC that runs OBS. OBS records with your graphics card's video encoder if it has one "
           "(NVIDIA NVENC, AMD AMF or Intel Quick Sync, picked in OBS's Output settings). Without one it uses "
           "the processor (x264), which can lower game frame rates.",
}

# One-line summary for the About page: (what, what it needs).
HARDWARE_SUMMARY = [
    ("Jarvis itself, wake word, normal speech recognition", "Any Windows 10/11 PC. No graphics card needed."),
    ("Use graphics card for speech (Voice page)", "A DirectX 12 graphics card (AMD, Intel or NVIDIA) with ~2 GB "
                                                 "free video memory."),
    ("Ollama (local) on the AI page", "A strong graphics card (NVIDIA, or an AMD Radeon card Ollama "
                                               "supports) with 8 GB+ video memory."),
    ("Local backup brain (AI page)", "Best with a graphics card with 6 GB+ video memory; works on the "
                                     "processor with 8 GB+ RAM, slowly."),
    ("OBS clips (Integrations page)", "Any PC; a graphics card's video encoder makes it lighter on games."),
]


# ---------------------------------------------------------------- pure logic
def autowrap(widget) -> None:
    """Make every wrapping label under widget wrap at the width it really has (never wider than it was
    asked to). Fixed wrap widths cut text off in themes with wider padding or bigger fonts (self-check)."""
    import tkinter as tk
    import customtkinter as ctk
    todo = [widget]
    while todo:
        w = todo.pop()
        todo.extend(w.winfo_children())
        if isinstance(w, ctk.CTkLabel) and not getattr(w, "_jarvis_wrap", None) and (w.cget("wraplength") or 0) > 0:
            _fit_wrap(tk, w)


def _fit_wrap(tk, lab) -> None:
    lab._jarvis_wrap = lab.cget("wraplength")          # the widest it may wrap at (unscaled pixels)
    master = lab.master

    def fit(_e=None):
        try:
            info = lab.pack_info() if lab.winfo_manager() == "pack" else {}
            if info.get("fill") in ("x", "both"):        # the packer gives it its real width
                avail = lab.winfo_width()
            else:                                        # stuck to the left: up to the parent's right edge
                padx = info.get("padx", 0)
                right = int(padx[-1] if isinstance(padx, (tuple, list)) else padx or 0)
                avail = master.winfo_width() - lab.winfo_x() - right
            if avail < 40:                               # not laid out yet
                return
            scale = lab._get_widget_scaling()
            want = max(60, min(lab._jarvis_wrap, int((avail - 6) / scale)))
            if abs(want - lab.cget("wraplength")) >= 2:
                lab.configure(wraplength=want)
        except tk.TclError:
            pass
    tk.Misc.bind(lab, "<Configure>", fit, "+")
    tk.Misc.bind(master, "<Configure>", fit, "+")


def find_settings(index, query: str) -> list[tuple[str, str]]:
    """Search the settings. index = [(page, label text), ...] in page order.
    Returns the entries whose label holds every word of the query, ignoring case.
    (The window also puts each page's name in the index, so "voice" finds the Voice page.)"""
    words = (query or "").lower().split()
    if not words:
        return []
    return [(page, text) for page, text in index if all(w in text.lower() for w in words)]


def label_to_key(labels: dict, label: str, default=None):
    for k, v in labels.items():
        if v == label:
            return k
    return default if default is not None else next(iter(labels))


def parse_list(text: str) -> list[str]:
    """Comma- or newline-separated words -> clean list."""
    out = []
    for part in (text or "").replace("\n", ",").split(","):
        part = part.strip()
        if part and part not in out:
            out.append(part)
    return out


def parse_pairs(rows) -> dict:
    """[(spoken, target), ...] -> dict, skipping blank rows."""
    out = {}
    for a, b in rows:
        a, b = (a or "").strip().lower(), (b or "").strip()
        if a and b:
            out[a] = b
    return out


def _num(raw, name, lo, hi, cast, errors):
    try:
        v = cast(str(raw).strip())
    except (TypeError, ValueError):
        errors.append(f"{name} must be a number.")
        return None
    if not lo <= v <= hi:
        errors.append(f"{name} must be between {lo} and {hi}.")
        return None
    return v


def is_live_only_model(name: str) -> bool:
    """Gemini Live models (e.g. gemini-3.8-live, *-native-audio-*) can't answer normal requests:
    Google returns 404 'not found' for them (seen in a real log 2026-11-17)."""
    parts = re.split(r"[-_.]", (name or "").lower())
    return "live" in parts or ("native" in parts and "audio" in parts)


def build_cfg(base: dict, form: dict) -> tuple[dict, list[str]]:
    """Turn raw form values into a new cfg. Returns (cfg, errors). `base` is not modified.

    Only keys present in `form` are changed. 'daily_limits' is {model: "250"};
    'app_aliases' is a list of (spoken, target) pairs.
    """
    cfg = copy.deepcopy(base)
    errors: list[str] = []
    f = form
    for k in ("model_main", "model_fallback", "user_title", "home_city", "tts_voice", "ptt_key",
              "mic_device", "speaker_device"):
        if k in f:
            cfg[k] = str(f[k]).strip()
    for k in ("model_main", "model_fallback", "tts_voice", "ptt_key"):
        if k in f and not cfg[k]:
            errors.append(f"'{k.replace('_', ' ')}' can't be empty.")
    for k, label in (("model_main", "Main model"), ("model_fallback", "Backup model")):
        if k in f and is_live_only_model(cfg[k]):
            errors.append(f"{label}: '{cfg[k]}' only works in Live mode. Put it in the Live model box "
                          f"instead, and use a normal model here (e.g. gemini-3.8-flash).")
    for k, allowed in (("personality", config.PERSONALITIES), ("history_mode", config.HISTORY_MODES),
                       ("reply_mode", config.REPLY_MODES), ("auto_look", tuple(AUTO_LOOK_LABELS)),
                       ("stt_model", config.STT_MODELS),
                       ("startup_greeting", tuple(GREETING_LABELS)), ("theme", tuple(THEME_LABELS)),
                       ("orb_side", tuple(ORB_SIDE_LABELS)),
                       ("settings_theme", tuple(SETTINGS_THEME_LABELS))):
        if k in f:
            if f[k] not in allowed:
                errors.append(f"Unknown choice for {k}.")
            else:
                cfg[k] = f[k]
    for k in ("clickup_team_id", "clickup_list_id", "clickup_list_name", "spotify_client_id"):
        if k in f:
            cfg[k] = str(f[k] or "").strip()
    if "live_model" in f:
        cfg["live_model"] = str(f["live_model"] or "").strip() or "gemini-3.8-live"
    if "live_idle_seconds" in f:
        v = _num(f["live_idle_seconds"], "Live mode idle seconds", 5, 300, float, errors)
        if v is not None:
            cfg["live_idle_seconds"] = v
    for k in ("wake_enabled", "ptt_enabled", "stop_word_enabled", "start_with_windows", "minimize_to_tray",
              "live_mode", "smart_tools",
              "keep_debug_clips", "stt_gpu", "listen_local", "learn_about_me", "morning_brief", "calendar_headsup",
              "calendar_enabled", "clickup_enabled", "clickup_headsup", "link_enabled"):
        if k in f:
            cfg[k] = bool(f[k])
    if "link_name" in f:
        from ..safe_text import safe_line
        cfg["link_name"] = safe_line(f["link_name"], 40)
    if "link_port" in f:
        v = _num(f["link_port"], "Network port", 1024, 65535, int, errors)
        if v is not None:
            cfg["link_port"] = v
    if "morning_brief_time" in f:
        t = str(f["morning_brief_time"] or "").strip()
        hm = parse_clock(t)
        if not hm:
            errors.append("Morning brief time must look like 08:00 or 7:30 am.")
        else:
            cfg["morning_brief_time"] = f"{hm[0]:02d}:{hm[1]:02d}"
    if "calendar_headsup_minutes" in f:
        v = _num(f["calendar_headsup_minutes"], "Heads-up minutes", 1, 120, int, errors)
        if v is not None:
            cfg["calendar_headsup_minutes"] = v
    if "clickup_headsup_minutes" in f:
        v = _num(f["clickup_headsup_minutes"], "ClickUp heads-up minutes", 1, 120, int, errors)
        if v is not None:
            cfg["clickup_headsup_minutes"] = v
    if "wake_model" in f:
        wm = str(f["wake_model"] or "").strip() or "hey_jarvis"
        if wm != "hey_jarvis" and (not wm.lower().endswith(".onnx") or "/" in wm or "\\" in wm):
            errors.append("Unknown wake word choice.")
        else:
            cfg["wake_model"] = wm
    if "voice_volume" in f:
        cfg["voice_volume"] = volume.clamp(f["voice_volume"])
    if "overlay_size" in f:
        from .overlay import clamp_size
        cfg["overlay_size"] = clamp_size(f["overlay_size"])
    if "wake_sensitivity" in f:
        v = _num(f["wake_sensitivity"], "Wake word sensitivity", 0.1, 0.9, float, errors)
        if v is not None:
            cfg["wake_sensitivity"] = round(v, 2)
    if "obs_port" in f:
        v = _num(f["obs_port"], "OBS port", 1, 65535, int, errors)
        if v is not None:
            cfg["obs_port"] = v
    if "followup_seconds" in f:
        v = _num(f["followup_seconds"], "Follow-up listening seconds", 0, 30, float, errors)
        if v is not None:
            cfg["followup_seconds"] = v
    if "listen_default_s" in f or "listen_max_s" in f:
        d = _num(f.get("listen_default_s", cfg["listen_default_s"]), "Listen length", 1, 600, int, errors)
        m = _num(f.get("listen_max_s", cfg["listen_max_s"]), "Longest listen", 1, 600, int, errors)
        if d is not None and m is not None:
            if d > m:
                errors.append("The default listen length can't be longer than the maximum.")
            else:
                cfg["listen_default_s"], cfg["listen_max_s"] = d, m
    if "daily_limits" in f:
        lims = {}
        for model, raw in f["daily_limits"].items():
            v = _num(raw, f"Daily limit for {model}", 1, 1_000_000, int, errors)
            if v is not None:
                lims[model] = v
        if lims:
            cfg["daily_limits"] = {**cfg.get("daily_limits", {}), **lims}
    if "app_aliases" in f:
        cfg["app_aliases"] = parse_pairs(f["app_aliases"])
    for k in ("game_list", "never_screenshot"):
        if k in f:
            cfg[k] = f[k] if isinstance(f[k], list) else parse_list(f[k])
    # picking a virtual input (shown only after ticking "show virtual inputs") unlocks it by name
    virtual = f.get("virtual_inputs") or ()
    if cfg.get("mic_device") in virtual:
        allowed = list(cfg.get("allowed_virtual_mics") or [])
        if cfg["mic_device"] not in allowed:
            allowed.append(cfg["mic_device"])
        cfg["allowed_virtual_mics"] = allowed
    return cfg, errors


def move_item(items: list, i: int, d: int) -> list:
    """Copy of items with item i moved up (d=-1) or down (d=1); out-of-range moves do nothing."""
    out = list(items)
    j = i + d
    if 0 <= i < len(out) and 0 <= j < len(out):
        out[i], out[j] = out[j], out[i]
    return out


def mask_key(key: str | None) -> str:
    if not key:
        return "No key saved yet"
    return f"Key saved (...{key[-4:]})"


def format_usage(rows) -> list[str]:
    out = []
    for model, used, limit in rows:
        pct = f" ({used * 100 // limit}%)" if limit else ""
        out.append(f"{model}: {used} of {limit or '?'} today{pct}")
    return out


def parse_args_text(text: str) -> tuple[dict, str | None]:
    """'level=40, name="chrome"' or a JSON object -> dict. Returns (args, error)."""
    text = (text or "").strip()
    if not text:
        return {}, None
    if text.startswith("{"):
        try:
            v = json.loads(text)
        except ValueError:
            return {}, "The options aren't valid JSON."
        return (v, None) if isinstance(v, dict) else ({}, "The options must be name=value pairs.")
    args = {}
    for part in text.split(","):
        if "=" not in part:
            return {}, f"'{part.strip()}' should look like name=value."
        k, v = part.split("=", 1)
        v = v.strip()
        try:
            v = json.loads(v)
        except ValueError:
            pass  # plain text stays a string
        args[k.strip()] = v
    return args, None


# ---------------------------------------------------------------- widgets
class _Hooks:
    def __init__(self, hooks):
        self._h = hooks or {}

    def get(self, name):
        if isinstance(self._h, dict):
            return self._h.get(name)
        return getattr(self._h, name, None)

    def call(self, name, *args, default=None):
        fn = self.get(name)
        if not callable(fn):
            return default
        try:
            return fn(*args)
        except Exception:
            log.exception("settings hook %s failed", name)
            return default


class _Rows:
    """Editable list of (a, b) text pairs."""

    def __init__(self, ctk, parent, pairs, ph_a, ph_b):
        self.ctk, self.ph_a, self.ph_b = ctk, ph_a, ph_b
        self.frame = ctk.CTkFrame(parent, fg_color="transparent")
        self.rows = []
        for a, b in pairs:
            self.add(a, b)
        ctk.CTkButton(self.frame, text="Add row", width=90, command=self.add, **style.SECONDARY).pack(anchor="w", pady=2)

    def add(self, a="", b=""):
        ctk = self.ctk
        row = ctk.CTkFrame(self.frame, fg_color="transparent")
        row.pack(fill="x", pady=1)
        ea = ctk.CTkEntry(row, placeholder_text=self.ph_a, width=150)
        eb = ctk.CTkEntry(row, placeholder_text=self.ph_b)
        ea.pack(side="left", padx=2)
        eb.pack(side="left", padx=2, fill="x", expand=True)
        if a:
            ea.insert(0, a)
        if b:
            eb.insert(0, b)
        item = (row, ea, eb)
        ctk.CTkButton(row, text="Remove", width=70, command=lambda: self._remove(item),
                      **style.SECONDARY).pack(side="left", padx=(4, 0))
        self.rows.append(item)

    def _remove(self, item):
        item[0].destroy()
        self.rows.remove(item)

    def values(self):
        return [(ea.get(), eb.get()) for _, ea, eb in self.rows]

    def pack(self, **kw):
        self.frame.pack(**kw)


class SettingsWindow:
    """SettingsWindow(root_or_None, cfg, hooks).

    Builds a CTkToplevel (or a CTk window when root is None). Useful members:
    .win (the window), .vars (name -> tk variable), .collect_form(), .save(), .close(),
    .show(), .wake_result(text).
    """

    def __init__(self, root, cfg, hooks=None, *, hidden=False):
        import customtkinter as ctk
        self.ctk = ctk
        self.cfg = copy.deepcopy(cfg)
        for k, v in NEW_DEFAULTS.items():
            self.cfg.setdefault(k, v)
        self.h = _Hooks(hooks)
        self.look = settings_themes.apply(self.cfg.get("settings_theme"))   # this window's colours
        style.apply_theme(ctk)
        self.win = ctk.CTkToplevel(root) if root is not None else ctk.CTk()
        from jarvis import __version__
        self.win.title(f"Jarvis settings - version {__version__}")
        self.win.geometry("960x680")
        self.win.minsize(820, 560)
        self.vars = {}
        self.hovers: dict[str, str] = {}                # caption -> hover description (for tests)
        self.search_index: list[tuple[str, str]] = []   # (page, label text), for find_settings
        self._search_widgets: list = []                 # widget for each search_index entry (None = page name)
        self._building = None                           # page being built, so labels land in the index
        self._lit: list = []                            # (widget, old colour) highlighted by the search
        self.page = None                                # page shown now
        self._meter_job = None
        self._on_voice_tab = False
        self._pending: list[str] = []                   # pages whose contents aren't built yet
        self._pending_job = None
        self.result = None
        self._build()
        self.shell.pack(fill="both", expand=True)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.bind("<Unmap>", self._on_unmap, add="+")
        if hidden:
            self.win.withdraw()

    # ---- helpers
    def _var(self, name, value, kind="str"):
        tk = {"str": self.ctk.StringVar, "bool": self.ctk.BooleanVar, "float": self.ctk.DoubleVar}[kind]
        v = tk(value=value)
        self.vars[name] = v
        return v

    def _label(self, parent, text, bold=False, wrap=640, color=None):
        kw = {"text": text, "anchor": "w", "justify": "left", "wraplength": wrap}
        if bold:
            kw["font"] = style.font(self.ctk, bold=True)
        if color:                        # "gray..." = a hint line (small, muted); "orange" = a warning
            muted = str(color).startswith("gray")
            kw["text_color"] = style.MUTED if muted else style.WARNING if color == "orange" else color
            if muted:
                kw["font"] = style.font(self.ctk, style.HINT_SIZE)
        lab = self.ctk.CTkLabel(parent, **kw)
        lab.pack(fill="x", padx=8, pady=(6, 0))
        if not color:                    # coloured lines are notes/warnings, not settings: keep them out of search
            self._index(text, lab)
        return lab

    def _index(self, text, widget):
        """Remember a label for the search box (only while the pages are being built)."""
        if self._building and str(text).strip():
            self.search_index.append((self._building, str(text)))
            self._search_widgets.append(widget)

    def _row(self, parent):
        row = self.ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=8)
        return row

    def _section(self, parent, title):
        """A rounded box with a small heading, grouping related settings. Returns the frame to fill.
        (The helpers pack with padx=8, so the inner frame's own 8 makes a 16 px margin.)"""
        card = self.ctk.CTkFrame(parent, fg_color=style.CARD_BG)
        card.pack(fill="x", padx=4, pady=(0, 12))
        head = self.ctk.CTkLabel(card, text=title.upper(), anchor="w", text_color=style.ACCENT_TEXT,
                                 font=style.font(self.ctk, style.SECTION_SIZE, bold=True))
        head.pack(fill="x", padx=16, pady=(12, 2))
        if self.look != "standard":
            try:
                settings_themes.decorate_section(self, self.look, card, head, title)
            except Exception:
                log.exception("settings theme %s", self.look)
        self._index(title, head)
        inner = self.ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=8, pady=(0, 10))
        return inner

    def _header(self, page, name):
        """Big page title and a one-line description (PAGE_INFO) at the top of a sidebar page."""
        ctk = self.ctk
        title = name + (" (not built yet)" if name in PLACEHOLDER_PAGES else "")
        ctk.CTkLabel(page, text=title, anchor="w", font=style.font(ctk, style.TITLE_SIZE, bold=True)
                     ).pack(fill="x", padx=12, pady=(2, 0))
        if PAGE_INFO.get(name):
            ctk.CTkLabel(page, text=PAGE_INFO[name], anchor="w", justify="left", wraplength=680,
                         text_color=style.MUTED).pack(fill="x", padx=12, pady=(0, 10))

    def _field(self, parent, caption, make, help=None, hover=None):
        """One setting on one line: its name on the left, the control (made by make(row)) on the right.
        Resting the mouse on either shows a short description (hover, else the help text)."""
        row = self.ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=5)
        if help in QUESTION_BUTTONS:
            self._help(row, help, side="right")
        w = make(row)
        w.pack(side="right")
        lab = self.ctk.CTkLabel(row, text=caption, anchor="w", justify="left", wraplength=380)
        lab.pack(side="left", fill="x", expand=True, padx=(0, 12))
        self._index(caption, lab)
        text = hover or HELP_TEXTS.get(help or "")
        if text:
            tip(lab, text)
            tip(w, text)
            self.hovers[caption] = text
        return w

    def _help(self, parent, key, side="left"):
        """A small "?" that shows HELP_TEXTS[key]."""
        b = self.ctk.CTkButton(parent, **style.ROUND_HELP, command=lambda: self._show_help(key))
        b.pack(side=side, padx=6)
        return b

    def _hw(self, parent, key):
        """The grey "Hardware: ..." line for HARDWARE_NOTES[key]. Searchable, so "graphics" or "GPU" finds it."""
        lab = self._label(parent, HARDWARE_NOTES[key], color="gray60")
        self._index(HARDWARE_NOTES[key], lab)
        return lab

    def _preview_look(self, label):
        """Show the chosen look on screen for a few seconds, without saving it."""
        key = next((k for k, v in THEME_LABELS.items() if v == label), "hud")
        side_var = self.vars.get("orb_side")
        side = next((k for k, v in ORB_SIDE_LABELS.items() if side_var and v == side_var.get()), None)
        self.h.call("preview_look", key, side)

    def _show_help(self, key):
        self._dialog("What does this mean?", HELP_TEXTS[key])

    def _dialog(self, title, text, buttons=("OK",), entry=None):
        """A small window in the Jarvis look (instead of Windows' plain message box).
        Waits until it's closed and returns the clicked button's text (None if closed with the X)."""
        ctk = self.ctk
        top = ctk.CTkToplevel(self.win)
        top.title(title)
        top.resizable(False, False)
        answer = {"v": None}
        card = ctk.CTkFrame(top, fg_color=style.CARD_BG)
        card.pack(fill="both", expand=True, padx=12, pady=(12, 0))
        ctk.CTkLabel(card, text=title, anchor="w", font=style.font(ctk, 15, bold=True)
                     ).pack(fill="x", padx=16, pady=(14, 4))
        ctk.CTkLabel(card, text=text, anchor="w", justify="left", wraplength=420
                     ).pack(fill="x", padx=16, pady=(0, 16))
        if entry is not None:                    # a text box (entry is its StringVar)
            box = ctk.CTkEntry(card, textvariable=entry, width=300)
            box.pack(fill="x", padx=16, pady=(0, 16))
            box.bind("<Return>", lambda e: pick(buttons[0]))
            top.after(120, box.focus_set)
        bar = ctk.CTkFrame(top, fg_color="transparent")
        bar.pack(fill="x", padx=12, pady=12)

        def pick(b):
            answer["v"] = b
            top.destroy()
        for i, b in enumerate(reversed(buttons)):    # the first button is the main one, on the right
            kw = {} if i == 0 else style.SECONDARY
            ctk.CTkButton(bar, text=b, width=90, command=lambda b=b: pick(b), **kw).pack(side="right", padx=(8, 0))
        try:
            top.update_idletasks()               # centre it over the settings window
            x = self.win.winfo_rootx() + (self.win.winfo_width() - top.winfo_reqwidth()) // 2
            y = self.win.winfo_rooty() + (self.win.winfo_height() - top.winfo_reqheight()) // 3
            top.geometry(f"+{max(0, x)}+{max(0, y)}")
            top.transient(self.win)
            top.after(50, lambda: (top.lift(), top.focus_force()))
            top.grab_set()
        except Exception:
            pass
        top.wait_window()
        return answer["v"]

    def _menu(self, parent, name, labels, current_key, caption, help=None):
        v = self._var(name, labels.get(current_key, list(labels.values())[0]))
        self._field(parent, caption, lambda r: self.ctk.CTkOptionMenu(r, variable=v, values=list(labels.values()),
                                                                     width=220), help, HOVER.get(name))
        return v

    def _entry(self, parent, name, value, caption, width=300):
        v = self._var(name, str(value))
        return self._field(parent, caption, lambda r: self.ctk.CTkEntry(r, textvariable=v, width=width),
                           hover=HOVER.get(name))

    def _check(self, parent, name, value, text, help=None):
        """An on/off switch (a bool setting)."""
        v = self._var(name, bool(value), "bool")
        self._field(parent, text, lambda r: self.ctk.CTkSwitch(r, text="", variable=v, onvalue=True,
                                                              offvalue=False, width=46), help, HOVER.get(name))
        return v

    # ---- build
    def _build(self, only=None):
        """Build everything into a new self.shell frame, which the caller packs (so nothing is drawn half-built).
        only=<page>: build just that page's contents now; the rest wait in self._pending (see _ensure_page)."""
        ctk = self.ctk
        # its own colour (not "transparent"): built before the window itself takes the new colour
        self.shell = shell = ctk.CTkFrame(self.win, fg_color=style.WINDOW_BG, corner_radius=0)
        bar = ctk.CTkFrame(shell, fg_color="transparent")
        bar.pack(side="bottom", fill="x", padx=16, pady=(8, 12))
        side = ctk.CTkFrame(shell, width=200, fg_color=style.SIDEBAR_BG)
        side.pack(side="left", fill="y", padx=(12, 0), pady=(12, 0))
        if settings_themes.sidebar_badge(self, self.look, side) is None:
            ctk.CTkLabel(side, text="\u25cf  JARVIS", anchor="w", text_color=style.ACCENT_TEXT,
                         font=style.font(ctk, 18, bold=True)).pack(fill="x", padx=16, pady=(14, 10))
        # search_var holds the query (tests set it directly). The entry has no textvariable so it can show
        # placeholder text; typing copies its text into search_var.
        self.search_var = ctk.StringVar()
        search = ctk.CTkEntry(side, width=176, height=32, placeholder_text="Search settings\u2026")
        search.pack(padx=12, pady=(0, 2))

        def typed(_e=None):
            text = search.get()
            if text != self.search_var.get():
                self.search_var.set(text)
        search.bind("<KeyRelease>", typed)
        search.bind("<<Paste>>", lambda e: search.after_idle(typed))
        self.search_info = ctk.CTkLabel(side, text="", height=18, text_color=style.MUTED,
                                        font=style.font(ctk, style.HINT_SIZE))
        self.search_info.pack(padx=12, pady=(0, 4))
        self.search_var.trace_add("write", lambda *_: self._search())
        body = ctk.CTkFrame(shell, fg_color="transparent")
        body.pack(side="left", fill="both", expand=True, padx=12, pady=(12, 0))
        self._builders = builders = {"General": self._general, "Look": self._look, "Voice": self._voice, "AI": self._ai,
                    "Memory & privacy": self._privacy, "PC & games": self._pc, "Screen & audio": self._screen_audio,
                    "Routines": self._routines, "Integrations": self._integrations, "Linked PCs": self._linked,
                    "About": self._about, "Minecraft": self._minecraft}
        self.pages, self.page_buttons, self._page_marks = {}, {}, {}
        for group, names in PAGE_GROUPS:
            if group:                                   # small accent heading above the group's pages
                ctk.CTkLabel(side, text=group.upper(), anchor="w", height=20, text_color=style.ACCENT_TEXT,
                             font=style.font(ctk, style.SECTION_SIZE, bold=True)).pack(fill="x", padx=(24, 12),
                                                                                       pady=(6, 0))
            else:                                       # no heading: a thin line instead
                ctk.CTkFrame(side, width=10, height=1, fg_color=style.HOVER_BG).pack(fill="x", padx=(20, 16), pady=(6, 3))
            for name in names:
                grey = name in PLACEHOLDER_PAGES
                item = ctk.CTkFrame(side, fg_color="transparent")
                item.pack(fill="x", padx=(8, 12), pady=0)
                self._page_marks[name] = ctk.CTkFrame(item, width=3, height=22, corner_radius=2,
                                                      fg_color="transparent")
                self._page_marks[name].pack(side="left", padx=(0, 4))
                self.page_buttons[name] = ctk.CTkButton(
                    item, text=name + (" (not built yet)" if grey else ""), anchor="w", height=27,
                    fg_color="transparent", text_color=style.MUTED if grey else style.TEXT,
                    hover_color=style.HOVER_BG, command=lambda n=name: self.show_page(n))
                self.page_buttons[name].pack(side="left", fill="x", expand=True)
                self.pages[name] = ctk.CTkFrame(body, fg_color="transparent")
                self._pending.append(name)
        for name in ([only] if only else list(self._pending)):
            self._ensure_page(name)
        self.show_page(only or PAGES[0])
        ctk.CTkButton(bar, **style.ROUND_HELP, command=self.show_manual_tests).pack(side="left")
        ctk.CTkLabel(bar, text="Tests to run", text_color=style.MUTED).pack(side="left", padx=(6, 12))
        ctk.CTkButton(bar, text="Send feedback", width=120, height=32, command=self.show_feedback,
                      **style.SECONDARY).pack(side="left", padx=(0, 12))
        self.status = ctk.CTkLabel(bar, text="", anchor="w")
        self.status.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(bar, text="Save", width=96, height=32, font=style.font(ctk, bold=True),
                      command=self.save).pack(side="right", padx=(8, 0))
        ctk.CTkButton(bar, text="Cancel", width=96, height=32, command=self.close,
                      **style.SECONDARY).pack(side="right")

    def _ensure_page(self, name):
        """Build a page's contents if that was put off (after a theme change)."""
        if name not in self._pending:
            return
        self._pending.remove(name)
        self._building = name
        try:
            self._index(name, None)                     # the page name itself is searchable
            self._header(self.pages[name], name)
            self._builders[name](self.pages[name])
            autowrap(self.pages[name])
        finally:
            self._building = None
        if not self._pending:                           # keep search results in sidebar order
            order = {n: i for i, n in enumerate(PAGES)}
            pairs = sorted(zip(self.search_index, self._search_widgets), key=lambda p: order.get(p[0][0], 99))
            self.search_index = [e for e, _ in pairs]
            self._search_widgets = [w for _, w in pairs]

    def _ensure_all(self):
        """Build every page still waiting (Save and search need them all)."""
        for name in list(self._pending):
            self._ensure_page(name)

    def _build_next_pending(self):
        """After a theme change: build the waiting pages one at a time while the window is idle."""
        self._pending_job = None
        if self._pending:
            self._ensure_page(self._pending[0])
        if self._pending:
            self._pending_job = self.win.after(30, self._build_next_pending)

    def _scroll(self, tab):
        f = self.ctk.CTkScrollableFrame(tab, fg_color="transparent")
        f.pack(fill="both", expand=True)
        return f

    def _general(self, tab):
        c = self.cfg
        p = self._scroll(tab)
        self._presets_section(p)
        s = self._section(p, "You and Jarvis")
        self._entry(s, "user_title", c["user_title"], "What Jarvis calls you (for example sir, or your name)", width=200)
        self._menu(s, "personality", PERSONALITY_LABELS, c["personality"], "Personality")
        self._menu(s, "reply_mode", REPLY_LABELS, c["reply_mode"], "How Jarvis replies")
        s = self._section(p, "Extra features")
        self._label(s, "Morning brief, Spotify, better hearing on your graphics card and more are off until "
                       "you want them. The guide shows each one and what hardware it needs.", color="gray60")
        row = self._row(s)
        self.ctk.CTkButton(row, text="Extra features guide...", width=180, command=lambda: self.h.call("open_extras"),
                           state="normal" if self.h.get("open_extras") else "disabled").pack(side="left", pady=(6, 4))
        self._index("Extra features guide", None)
        s = self._section(p, "Startup and tray")
        self._menu(s, "startup_greeting", GREETING_LABELS, c["startup_greeting"], "Greeting at startup")
        self._check(s, "start_with_windows", c["start_with_windows"], "Start Jarvis when Windows starts")
        self._check(s, "minimize_to_tray", c.get("minimize_to_tray", False),
                    "Minimize to the tray instead of the taskbar")
        self._check(s, "morning_brief", c.get("morning_brief", False),
                    "Morning brief: say the Daily brief (weather, calendar) at this time each day")
        self._entry(s, "morning_brief_time", c.get("morning_brief_time", "08:00"),
                    "Morning brief time (for example 08:00)", width=80)

    # ---- presets (Settings > General): fill in many settings at once; Save keeps them, Cancel undoes
    def _presets_section(self, p):
        ctk = self.ctk
        s = self._section(p, "Presets")
        self._label(s, "Change lots of settings in one click. Nothing is kept until you click Save.", color="gray60")
        self._index("Preset", None)
        self._preset_pick = None
        self._preset_cards = {}
        grid = ctk.CTkFrame(s, fg_color="transparent")
        grid.pack(fill="x", padx=8, pady=(8, 0))
        for col in range(3):
            grid.grid_columnconfigure(col, weight=1, uniform="preset")
        suggested = presets.suggest()
        for i, pr in enumerate(presets.BUILT_IN):
            self._preset_card(grid, pr, suggested == pr.id).grid(row=i // 3, column=i % 3, sticky="nsew",
                                                                  padx=4, pady=4)
        self.user_presets_row = ctk.CTkFrame(s, fg_color="transparent")
        self.user_presets_row.pack(fill="x", padx=8, pady=(6, 0))
        self._fill_user_presets()
        self.preset_changes = ctk.CTkFrame(s, fg_color="transparent")
        self.preset_changes.pack(fill="x", padx=8)

    def _preset_card(self, parent, pr, suggested):
        ctk = self.ctk
        card = ctk.CTkFrame(parent, fg_color=style.INNER_BG, border_width=1, border_color=style.FIELD_BORDER,
                            corner_radius=style.RADIUS + 2)
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(9, 0))
        if suggested:                            # its own line, so it never crowds a long name
            badge = ctk.CTkLabel(top, text=" Suggested for this PC ", fg_color=style.ACCENT,
                                 text_color=style.BUTTON_TEXT, corner_radius=10, height=20,
                                 font=style.font(ctk, 11, bold=True))
            badge.pack(anchor="w", pady=(0, 4))
            tip(badge, "Picked from this PC's graphics card, memory and processor.")
        ctk.CTkLabel(top, text=pr.name, anchor="w", font=style.font(ctk, 14, bold=True)).pack(anchor="w")
        ctk.CTkLabel(card, text=pr.about, anchor="nw", justify="left", wraplength=190, text_color=style.MUTED,
                     font=style.font(ctk, style.HINT_SIZE)).pack(fill="x", padx=10, pady=(2, 0))
        tag = ctk.CTkLabel(card, text=f" {pr.hardware} ", height=20, corner_radius=10,
                           fg_color=style.FIELD_BG,
                           text_color=style.WARNING if pr.gpu else style.MUTED, font=style.font(ctk, 11))
        tag.pack(anchor="w", padx=10, pady=(6, 10))
        self._index(f"{pr.name} preset", None)   # names only: descriptions would steal searches like "screenshot"
        hint = f"{pr.about} {pr.hardware}." + (" " + HARDWARE_NOTES["stt_gpu"] if pr.gpu else "")
        for w in (card, *card.winfo_children(), *top.winfo_children()):
            w.bind("<Button-1>", lambda e, pr=pr: self._pick_preset(pr.id, pr.name, pr.settings))
            try:
                w.configure(cursor="hand2")
            except Exception:
                pass
        tip(card, hint)
        self._preset_cards[pr.id] = card
        return card

    def _fill_user_presets(self):
        ctk, row = self.ctk, self.user_presets_row
        for w in row.winfo_children():
            w.destroy()
        mine = presets.load_user()
        ctk.CTkLabel(row, text="Your presets:", text_color=style.MUTED,
                     font=style.font(ctk, style.HINT_SIZE)).pack(side="left", padx=(0, 6), pady=4)
        for name, settings in mine.items():
            pill = ctk.CTkFrame(row, fg_color="transparent")
            pill.pack(side="left", padx=(0, 6), pady=4)
            ctk.CTkButton(pill, text=name, width=40, height=28, corner_radius=14, **style.SECONDARY,
                          command=lambda n=name, st=settings: self._pick_preset("user:" + n, n, st)
                          ).pack(side="left")
            b = ctk.CTkButton(pill, text="\u00d7", width=24, height=24, corner_radius=12, **style.SECONDARY,
                              command=lambda n=name: self._delete_user_preset(n))
            b.pack(side="left", padx=(2, 0))
            tip(b, f'Delete the preset "{name}"')
        b = ctk.CTkButton(row, text="+ Save as preset", height=28, corner_radius=14,
                          **style.SECONDARY, command=self._save_user_preset)
        b.pack(side="left", pady=4)
        tip(b, "Save the current settings as your own preset. It keeps the settings presets cover (hearing, replies, screenshots, history, look...) under a name "
               "you choose, so you can switch back in one click.")

    def _preset_now(self) -> dict:
        """The preset settings as the window shows them right now (not yet saved)."""
        self._ensure_all()
        labelled = {"reply_mode": REPLY_LABELS, "auto_look": AUTO_LOOK_LABELS, "history_mode": HISTORY_LABELS,
                    "theme": THEME_LABELS}
        now = {}
        for k in presets.KEYS:
            v = self.vars.get(k)
            if v is None:
                now[k] = self.cfg.get(k, config.DEFAULTS.get(k))
            elif k in labelled:
                now[k] = label_to_key(labelled[k], v.get())
            else:
                now[k] = v.get()
        return now

    def _preset_value_text(self, key, value):
        labels = {"reply_mode": REPLY_LABELS, "auto_look": AUTO_LOOK_LABELS, "theme": THEME_LABELS,
                  "history_mode": {"session": "Session only", "log": "Readable log", "remember": "Remember"}}
        if key in labels:
            return labels[key].get(value, str(value))
        if isinstance(value, bool):
            return "On" if value else "Off"
        return str(value)

    def _pick_preset(self, pid, name, settings):
        """Fill the preset into the form (Save keeps it) and list what changed."""
        ctk = self.ctk
        changed = presets.changes(settings, self._preset_now())
        labelled = {"reply_mode": REPLY_LABELS, "auto_look": AUTO_LOOK_LABELS, "history_mode": HISTORY_LABELS,
                    "theme": THEME_LABELS}
        for k, _old, new in changed:
            v = self.vars.get(k)
            if v is not None:
                v.set(labelled[k].get(new, new) if k in labelled else new)
        self._preset_pick = pid
        for cid, card in self._preset_cards.items():
            card.configure(border_width=2 if cid == pid else 1,
                           border_color=style.ACCENT_TEXT if cid == pid else style.FIELD_BORDER)
        box = self.preset_changes
        for w in box.winfo_children():
            w.destroy()
        if not changed:
            ctk.CTkLabel(box, text=f"You're already using the {name} settings.", anchor="w",
                         text_color=style.MUTED).pack(fill="x", pady=(8, 2))
            return
        n = len(changed)
        ctk.CTkLabel(box, text_color=style.ACCENT_TEXT, text=f"\u25cf  {name} changes {n} setting{'s' if n != 1 else ''} "
                               f"(Save to keep, Cancel to undo):", anchor="w",
                     font=style.font(ctk, bold=True)).pack(fill="x", pady=(10, 4))
        for k, old, new in changed:
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(fill="x", pady=1)
            ctk.CTkLabel(row, text=presets.NAMES[k], anchor="w").pack(side="left")
            ctk.CTkLabel(row, text=self._preset_value_text(k, new), text_color=style.ACCENT_TEXT,
                         font=style.font(ctk, bold=True)).pack(side="right")
            ctk.CTkLabel(row, text=f"{self._preset_value_text(k, old)}  \u2192  ", text_color=style.MUTED
                         ).pack(side="right")
        if presets.needs_restart(changed):
            self._label(box, "Restart Jarvis after saving for the hearing change to take effect.", color="gray60")

    def _save_user_preset(self):
        var = self.ctk.StringVar()
        while True:
            pick = self._dialog("Save as a preset", "Name for this preset (for example Streaming). It keeps how "
                                "Jarvis hears, replies, takes screenshots, keeps history and looks.",
                                buttons=("Save", "Cancel"), entry=var)
            if pick != "Save":
                return
            name = presets.clean_name(var.get())
            if name in presets.load_user() and not self._ask_yes("Replace preset?",
                                                                 f'Replace your preset "{name}"?'):
                continue
            problem = presets.save_user(name, self._preset_now())
            if not problem:
                break
            self._dialog("Save as a preset", problem)
        self._fill_user_presets()

    def _delete_user_preset(self, name):
        if self._ask_yes("Delete preset?", f'Delete your preset "{name}"? Your settings stay as they are.'):
            presets.delete_user(name)
            self._fill_user_presets()

    def _look(self, tab):
        c = self.cfg
        p = self._scroll(tab)
        s = self._section(p, "On-screen panel")
        look = self._menu(s, "theme", THEME_LABELS, c["theme"], "Look of the on-screen panel")
        row = self._row(s)
        self.ctk.CTkButton(row, text="Preview", width=90, command=lambda: self._preview_look(look.get()),
                           state="normal" if self.h.get("preview_look") else "disabled").pack(side="right", pady=(0, 4))
        self._menu(s, "orb_side", ORB_SIDE_LABELS, c.get("orb_side", "left"),
                   "Side of the panel the orb sits on (every look)")
        self._size_row(s)
        self._label(s, "Drag the panel's left or right edge in move mode to make it wider or narrower "
                       "(tray menu > Move on-screen panel).", color="gray60")
        self._hw(s, "theme")
        s = self._section(p, "Settings window")
        self._menu(s, "settings_theme", SETTINGS_THEME_LABELS, c.get("settings_theme", "standard"),
                   "Look of this settings window (matches a pop-up look)")
        self._label(s, "Click Save to see it.", color="gray60")
        self._hw(s, "settings_theme")

    def _privacy_note(self, p):
        box = self._section(p, "Privacy")
        self._label(box, "Your questions, relevant notes (never secret ones), Calendar/ClickUp details, "
                         "and screenshots or PC audio when you ask, are sent to the AI services you add "
                         "(Google, OpenAI, Anthropic, etc.). Free tiers may use this data to improve their "
                         "products.", color="orange")

    def _privacy(self, tab):
        ctk, c = self.ctk, self.cfg
        p = self._scroll(tab)
        self._privacy_note(p)
        s = self._section(p, "Notes")
        self._label(s, 'Things you asked Jarvis to remember ("remember ..."). Edit or delete them here.',
                    color="gray60")
        self.notes_frame = ctk.CTkFrame(s, fg_color="transparent")
        self.notes_frame.pack(fill="x", padx=8, pady=(4, 0))
        self._fill_notes()
        s = self._section(p, "Learn about me")
        self._check(s, "learn_about_me", c.get("learn_about_me", False),
                    "Learn about me: remember lasting facts from what you say", help="learn_about_me")
        self._label(s, "Only your own words are used, never screen or web text. Say \"what do you know about "
                       "me?\" or \"forget that ...\". Say \"off the record\" to skip one.", color="gray60")
        self._knows(p)
        s = self._section(p, "Conversation history")
        self._menu(s, "history_mode", HISTORY_LABELS, c["history_mode"], "Conversation history", help="history_mode")
        ctk.CTkButton(s, text="Clear history", width=120, command=self._clear_history, **style.SECONDARY,
                      state="normal" if self.h.get("clear_history") else "disabled").pack(anchor="w", padx=8, pady=4)
        self._index("Clear history", None)

    def _screen_audio(self, tab):
        ctk, c = self.ctk, self.cfg
        p = self._scroll(tab)
        s = self._section(p, "Screenshots")
        self._menu(s, "auto_look", AUTO_LOOK_LABELS, c["auto_look"], "Let Jarvis look at your screen", help="auto_look")
        self._hw(s, "auto_look")
        self._label(s, 'Warning: "Always" sends whatever is on your screen to your AI service with every question.',
                    color="orange")
        self._label(s, "Never take a screenshot when the window name contains (separated by commas)")
        self.never_box = ctk.CTkTextbox(s, height=60)
        self.never_box.pack(fill="x", padx=8, pady=(4, 0))
        self.never_box.insert("1.0", ", ".join(c["never_screenshot"]))
        s = self._section(p, "Listening to PC audio")
        self._label(s, 'Only when you ask, for example "listen to this, what song is it?".', color="gray60")
        self._entry(s, "listen_default_s", c["listen_default_s"], "Listening to PC audio: default seconds", width=80)
        self._entry(s, "listen_max_s", c["listen_max_s"], "Listening to PC audio: longest allowed seconds", width=80)
        self._hw(s, "listen")
        self._check(s, "listen_local", c.get("listen_local", True), "Write out speech on this PC")
        self._label(s, hardware.listen_estimate_text(hardware.this_pc(), c, hardware.measured("listen")),
                    color="gray60")
        self._hw(s, "listen_local")

    # ---------- AI page: every AI service in one list (Gemini's key and models are on its own card) ----------
    def _ai(self, tab):
        ctk, c = self.ctk, self.cfg
        p = self._scroll(tab)
        self.prov_list = copy.deepcopy(self.cfg.get("providers") or [dict(providers.GEMINI_ENTRY)])
        if not any(e.get("kind") == "gemini" for e in self.prov_list):    # keep a place for the Gemini key
            self.prov_list.append({**providers.GEMINI_ENTRY, "enabled": False, "placeholder": True})
        self.prov_keys: dict[str, str] = {}
        self.prov_rows: list[dict] = []
        self._gemini_typed = ""                    # a Gemini key typed but not saved yet (kept across redraws)
        self._var("model_main", c["model_main"])  # made once, so typed model names survive Move up/down
        self._var("model_fallback", c["model_fallback"])
        s = self._section(p, "Your AI services")
        self._label(s, "Jarvis asks the top service first. When it runs out or fails, it moves down the "
                       "list, tells you once, and goes back up when the top one works again. Keys are kept "
                       "in Windows Credential Manager.", wrap=660)
        self._hw(s, "providers")
        self.prov_frame = ctk.CTkFrame(s, fg_color="transparent")
        self.prov_frame.pack(fill="x", padx=8, pady=(8, 0))
        self._prov_draw()
        add = ctk.CTkFrame(s, fg_color="transparent")
        add.pack(fill="x", padx=8, pady=(4, 4))
        names = {p["name"]: k for k, p in providers.PRESETS.items()}
        self.prov_add_var = ctk.StringVar(value=next(iter(names)))
        ctk.CTkOptionMenu(add, variable=self.prov_add_var, values=list(names), width=200).pack(side="left")
        ctk.CTkButton(add, text="Add provider", width=110,
                      command=lambda: self._prov_add(names[self.prov_add_var.get()])).pack(side="left", padx=8)
        self._index("Add provider", None)
        self._local_brain_section(p)
        s = self._section(p, "Today's free requests")
        self._label(s, "Limits can be edited, because Google changes them.", color="gray60")
        self.usage_frame = ctk.CTkFrame(s, fg_color="transparent")
        self.usage_frame.pack(fill="x", padx=8, pady=(4, 0))
        self._fill_usage()
        s = self._section(p, "Smart tools")
        self._check(s, "smart_tools", c.get("smart_tools", True),
                    "Smart tools: send the AI only the skills that fit each question", help="smart_tools")

    def _local_brain_section(self, p):
        """One button: install Ollama, download the model that fits this PC, add it last in the list, time it."""
        ctk = self.ctk
        s = self._section(p, "Local backup brain")
        self._label(s, "A free AI on this PC, used only when the services above run out or the internet is down.",
                    wrap=660)
        self.brain_est = self._label(s, hardware.brain_estimate_text(hardware.this_pc(), hardware.measured("brain")),
                                     color="gray60")
        self._hw(s, "local_brain")
        r = ctk.CTkFrame(s, fg_color="transparent")
        r.pack(fill="x", padx=8, pady=(6, 0))
        done = local_brain.is_set_up(self.cfg)
        self.brain_btn = ctk.CTkButton(r, text="Set up again" if done else "Set up local brain", width=150,
                                       command=self._setup_local_brain)
        self.brain_btn.pack(side="left")
        tip(self.brain_btn, HOVER["local_brain"])
        self._index("Set up local brain", self.brain_btn)
        self.brain_status = ctk.CTkLabel(r, text="Ready: it's in your list above." if done else "",
                                         anchor="w", justify="left", wraplength=440)
        self.brain_status.pack(side="left", padx=10, fill="x", expand=True)
        self.brain_bar = ctk.CTkProgressBar(s, height=8)
        self.brain_bar.set(0)

    def _setup_local_brain(self):
        self.brain_btn.configure(state="disabled")

        def ui(fn):
            try:
                self.win.after(0, fn)
            except Exception:
                pass

        def progress(text, frac):
            def show():
                self.brain_status.configure(text=text)
                if frac is not None:
                    if not self.brain_bar.winfo_ismapped():
                        self.brain_bar.pack(fill="x", padx=16, pady=(6, 4))
                    self.brain_bar.set(frac)
            ui(show)

        def work():
            try:
                m = local_brain.setup(progress)
            except local_brain.SetupError as e:
                msg = str(e)
            except Exception:
                log.exception("local brain setup failed")
                msg = "Setting up the local brain failed. The details are in the log."
            else:
                ui(lambda: self._local_brain_ready(m))
                return
            ui(lambda: (self.brain_status.configure(text=msg), self.brain_btn.configure(state="normal"),
                        self.brain_bar.pack_forget()))
        threading.Thread(target=work, daemon=True, name="local-brain-setup").start()

    def _local_brain_ready(self, measured):
        """Saved straight away (no extra Save click): the list on screen and the saved settings both get it."""
        self._prov_sync()
        self.prov_list = local_brain.with_local_brain(self.prov_list)
        self._prov_draw()
        cfg = copy.deepcopy(self.cfg)
        cfg["providers"] = local_brain.with_local_brain(cfg.get("providers") or [dict(providers.GEMINI_ENTRY)])
        config.save(cfg)
        self.cfg = cfg
        self.h.call("apply", cfg)
        self.brain_bar.pack_forget()
        self.brain_btn.configure(state="normal", text="Set up again")
        self.brain_est.configure(text=hardware.brain_estimate_text(hardware.this_pc(), measured))
        self.brain_status.configure(text="Ready: it's at the bottom of your list above.")

    def _gemini_card(self, box):
        """Gemini's key and models, on its card in the list (redrawn when the list moves)."""
        ctk = self.ctk
        self.key_status = ctk.CTkLabel(box, text=mask_key(secrets.get_api_key()), anchor="w",
                                       text_color=style.MUTED, font=style.font(ctk, style.HINT_SIZE))
        self.key_status.pack(fill="x", padx=12, pady=(2, 0))
        r = ctk.CTkFrame(box, fg_color="transparent")
        r.pack(fill="x", padx=12, pady=4)
        self.key_entry = ctk.CTkEntry(r, show="*", width=300, placeholder_text="Paste a new key here to change it")
        if self._gemini_typed:
            self.key_entry.insert(0, self._gemini_typed)
        self.key_entry.pack(side="left")
        ctk.CTkButton(r, text="Test key", width=80, command=self._test_key,
                      state="normal" if self.h.get("test_key") else "disabled").pack(side="left", padx=8)
        self._index("Google Gemini API key", None)
        inner = ctk.CTkFrame(box, fg_color="transparent")
        inner.pack(fill="x", padx=4, pady=(0, 6))
        self._field(inner, "Main model", lambda r: ctk.CTkEntry(r, textvariable=self.vars["model_main"], width=240),
                    hover=HOVER.get("model_main"))
        self._field(inner, "Backup model (used when the main one runs out)",
                    lambda r: ctk.CTkEntry(r, textvariable=self.vars["model_fallback"], width=240),
                    hover=HOVER.get("model_fallback"))

    def _prov_sync(self):
        """Copy what's typed in the rows back into prov_list / prov_keys."""
        if getattr(self, "key_entry", None) is not None:
            try:
                self._gemini_typed = self.key_entry.get()
            except Exception:
                pass
        for row in self.prov_rows:
            e = row["entry"]
            e["enabled"] = bool(row["enabled"].get())
            if "models" in row:
                e["models"] = [m.strip() for m in row["models"].get().split(",") if m.strip()]
            if "base_url" in row:
                e["base_url"] = row["base_url"].get().strip()
            if "key" in row:
                k = secrets.clean_key(row["key"].get())
                if k:
                    self.prov_keys[e["id"]] = k

    def _prov_draw(self):
        ctk = self.ctk
        for w in self.prov_frame.winfo_children():
            w.destroy()
        self.prov_rows = []
        small = {"height": 28, **style.SECONDARY}
        for i, e in enumerate(self.prov_list):
            box = ctk.CTkFrame(self.prov_frame, fg_color=style.INNER_BG)
            box.pack(fill="x", pady=(0, 8))
            top = ctk.CTkFrame(box, fg_color="transparent")
            top.pack(fill="x", padx=12, pady=(10, 2))
            row = {"entry": e, "enabled": ctk.BooleanVar(value=e.get("enabled", True))}
            ctk.CTkSwitch(top, text=f"{i + 1}. {e['name']}", variable=row["enabled"], onvalue=True, offvalue=False,
                          font=style.font(ctk, bold=True)).pack(side="left")
            if e.get("kind") != "gemini":
                ctk.CTkButton(top, text="Remove", width=76, command=lambda i=i: self._prov_remove(i),
                              **{**small, **style.DANGER_BUTTON}).pack(side="right", padx=(6, 0))
            ctk.CTkButton(top, text="Move down", width=90, command=lambda i=i: self._prov_move(i, 1),
                          **small).pack(side="right", padx=(6, 0))
            ctk.CTkButton(top, text="Move up", width=80, command=lambda i=i: self._prov_move(i, -1),
                          **small).pack(side="right")
            if e.get("kind") != "gemini":
                preset = providers.PRESETS.get(e.get("preset"), {})
                caps = [c for c, on in (("pictures", e.get("images")), ("audio", e.get("audio"))) if on]
                ctk.CTkLabel(top, text="Understands: " + ", ".join(["text"] + caps), text_color=style.MUTED,
                             font=style.font(ctk, style.HINT_SIZE)).pack(side="left", padx=10)
                if not preset.get("no_key"):
                    have = secrets.get_provider_key(e["id"])
                    r = ctk.CTkFrame(box, fg_color="transparent")
                    r.pack(fill="x", padx=12, pady=4)
                    row["key"] = ctk.CTkEntry(r, show="*", width=300, placeholder_text=(
                        "Key saved. Paste a new one to change it" if have else "Paste your API key here"))
                    row["key"].pack(side="left")
                    ctk.CTkButton(r, text="Test key", width=80,
                                  command=lambda row=row: self._prov_test(row)).pack(side="left", padx=8)
                    if preset.get("key_url"):
                        ctk.CTkLabel(r, text=f"Get a key: {preset['key_url']}", text_color=style.MUTED,
                                     font=style.font(ctk, style.HINT_SIZE)).pack(side="left")
                else:
                    ctk.CTkButton(box, text="Test connection", width=120,
                                  command=lambda row=row: self._prov_test(row)).pack(anchor="w", padx=12, pady=4)
                if e.get("preset") == "custom" or not e.get("base_url"):
                    row["base_url"] = ctk.StringVar(value=e.get("base_url", ""))
                    ctk.CTkLabel(box, text="Web address (base URL), e.g. https://example.com/v1").pack(anchor="w", padx=12)
                    ctk.CTkEntry(box, textvariable=row["base_url"], width=360).pack(anchor="w", padx=12)
                row["models"] = ctk.StringVar(value=", ".join(e.get("models") or []))
                ctk.CTkLabel(box, text="Models to use, best first, separated by commas. Click Test key to see "
                                       "the names you can use.", anchor="w", justify="left",
                             wraplength=640).pack(fill="x", padx=12, pady=(4, 0))
                ctk.CTkEntry(box, textvariable=row["models"], width=420).pack(anchor="w", padx=12, pady=(0, 4))
                if e.get("preset") == "ollama":
                    ctk.CTkLabel(box, text=HARDWARE_NOTES["ollama"], text_color=style.MUTED, anchor="w",
                                 font=style.font(ctk, style.HINT_SIZE),
                                 justify="left", wraplength=640).pack(anchor="w", padx=12)
                row["status"] = ctk.CTkLabel(box, text="", wraplength=640, justify="left")
                row["status"].pack(anchor="w", padx=12, pady=(0, 6))
            else:
                self._gemini_card(box)
            self.prov_rows.append(row)
        autowrap(self.prov_frame)

    def _prov_add(self, preset):
        self._prov_sync()
        self.prov_list.append(providers.new_entry(preset, {e["id"] for e in self.prov_list}))
        self._prov_draw()

    def _prov_move(self, i, d):
        self._prov_sync()
        self.prov_list = move_item(self.prov_list, i, d)
        self._prov_draw()

    def _prov_remove(self, i):
        self._prov_sync()
        self.prov_list.pop(i)
        self._prov_draw()

    def _prov_test(self, row):
        import threading
        self._prov_sync()
        e = dict(row["entry"])
        key = self.prov_keys.get(e["id"]) or secrets.get_provider_key(e["id"]) or ""
        if not key and not providers.PRESETS.get(e.get("preset"), {}).get("no_key"):
            return row["status"].configure(text="Paste a key first.")
        row["status"].configure(text="Testing...")

        def work():
            try:
                models = providers.make_adapter(e).list_models(key)
                msg = f"Key works. {len(models)} models available: " + ", ".join(models[:40])
            except providers.ProviderError as ex:
                msg = "Key problem: " + ("the key was refused." if ex.code in (401, 403) else str(ex)[:200])
            except Exception as ex:
                msg = f"Couldn't reach {e['name']}: {str(ex)[:150]}"
            try:
                self.win.after(0, lambda: row["status"].configure(text=msg))
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def _fill_usage(self):
        ctk = self.ctk
        for w in self.usage_frame.winfo_children():
            w.destroy()
        used = {m: u for m, u, _ in (self.h.call("check_usage", default=None) or [])}
        self.limit_vars = {}
        limits = self.cfg.get("daily_limits", {})
        for model in dict.fromkeys([self.cfg["model_main"], self.cfg["model_fallback"], *used, *limits]):
            u = used.get(model)
            r = ctk.CTkFrame(self.usage_frame, fg_color="transparent")
            r.pack(fill="x", pady=1)
            ctk.CTkLabel(r, text=f"{model}: used {'?' if u is None else u} of", anchor="w", width=300).pack(side="left")
            v = ctk.StringVar(value=str(limits.get(model, "")))
            ctk.CTkEntry(r, textvariable=v, width=80).pack(side="left")
            self.limit_vars[model] = v

    def _voice(self, tab):
        ctk, c = self.ctk, self.cfg
        p = self._scroll(tab)
        try:
            from ..voice import devices
            ins = [d["name"] for d in devices.list_inputs(c.get("allowed_virtual_mics", ()))]
            self.virtual_inputs = [d["name"] for d in devices.list_virtual_inputs() if d["name"] not in ins]
            outs = [d["name"] for d in devices.list_outputs()]
        except Exception:
            log.exception("could not list audio devices")
            ins, outs, self.virtual_inputs = [], [], []
        s = self._section(p, "Microphone")
        v = self._var("mic_device", c["mic_device"] or DEFAULT_DEVICE)
        mic_menu = self._field(s, "Microphone. Jarvis only listens to this microphone.",
                               lambda r: ctk.CTkOptionMenu(r, variable=v, values=[DEFAULT_DEVICE, *ins], width=260),
                               hover=HOVER["mic"])
        if self.virtual_inputs:
            show = ctk.BooleanVar(value=False)

            def toggle():
                extra = self.virtual_inputs if show.get() else []
                mic_menu.configure(values=[DEFAULT_DEVICE, *ins, *extra])
            self._field(s, "Show virtual inputs (advanced)",
                        lambda r: ctk.CTkSwitch(r, text="", variable=show, onvalue=True, offvalue=False, width=46,
                                                command=toggle), help="virtual_mics")
            self._label(s, "Only pick a virtual input (like VB-Cable) if it carries just your own voice. "
                           "If it also carries game, music or Discord sound, Jarvis may wake itself up.",
                        color="gray")
        self.meter = self._field(s, "Mic level (speak to see it move)", lambda r: ctk.CTkProgressBar(r, width=260),
                                 hover=HOVER["meter"])
        self.meter.set(0)
        row = self._row(s)
        row.pack_configure(pady=(4, 0))
        ctk.CTkButton(row, text="Test wake word", width=130, command=self._test_wake,
                      state="normal" if self.h.get("test_wake") else "disabled").pack(side="left")
        self.wake_label = ctk.CTkLabel(row, text="", anchor="w")
        self.wake_label.pack(side="left", padx=8)
        s = self._section(p, "Speaker and voice")
        v = self._var("speaker_device", c["speaker_device"] or DEFAULT_DEVICE)
        self._field(s, "Speaker", lambda r: ctk.CTkOptionMenu(r, variable=v, values=[DEFAULT_DEVICE, *outs],
                                                             width=260), hover=HOVER["speaker"])
        self._volume_row(s)
        v = self._var("tts_voice", c["tts_voice"])
        self._field(s, "Voice (pick one, or type any edge-tts voice name)",
                    lambda r: ctk.CTkComboBox(r, variable=v, values=VOICES, width=260), hover=HOVER["voice"])
        self._label(s, "\"jamaican\" = Meta's Jamaican voice on this PC (runs on the CPU, no graphics card "
                       "needed; first use downloads ~115 MB; best with the Jamaican personality).\n"
                       "\"jamaican-gemini\" = a more natural Jamaican voice from Google's Gemini (online, uses your "
                       "Gemini key, no graphics card needed; about 100 free replies a day per voice model, then "
                       "\"jamaican\" takes over).", color="gray60")
        self._index("Voice (pick one, or type any edge-tts voice name). \"jamaican\" = Meta's Jamaican voice "
                    "on this PC (runs on the CPU, no graphics card needed). \"jamaican-gemini\" = Gemini's "
                    "Jamaican voice (online, uses your Gemini key)", None)
        s = self._section(p, "Wake word")
        self._check(s, "wake_enabled", c["wake_enabled"], "Wake word on")
        self._wake_picker(s)
        v = self._var("wake_sensitivity", float(c["wake_sensitivity"]), "float")
        self._field(s, "Wake word sensitivity (low = strict, high = picks up more)",
                    lambda r: ctk.CTkSlider(r, from_=0.1, to=0.9, variable=v, width=220), help="wake_sensitivity")
        self._hw(s, "wake_word")
        s = self._section(p, "Push-to-talk and follow-ups")
        self._check(s, "ptt_enabled", c["ptt_enabled"], "Push-to-talk (hold a key to speak)")
        self._entry(s, "ptt_key", c["ptt_key"], "Push-to-talk key (for example ctrl_r, alt_r, f8)", width=150)
        self._entry(s, "followup_seconds", c["followup_seconds"],
                    "Keep listening after a reply for this many seconds (0 = off)", width=80)
        self._check(s, "stop_word_enabled", c["stop_word_enabled"], 'Saying "stop" interrupts Jarvis')
        s = self._section(p, "Speech recognition")
        v = self._var("stt_model", c.get("stt_model", "base.en"))
        self._field(s, "Speech recognition model (small.en is more accurate, ~1 s slower; first use downloads "
                       "~480 MB; restart Jarvis after changing)",
                    lambda r: ctk.CTkOptionMenu(r, variable=v, values=list(config.STT_MODELS), width=150),
                    hover=HOVER["stt_model"])
        self._hw(s, "stt_model")
        self._check(s, "stt_gpu", c.get("stt_gpu", False),
                    "Use graphics card for speech (GPU; AMD, Intel or NVIDIA; restart Jarvis after changing)",
                    help="stt_gpu")
        self._hw(s, "stt_gpu")
        self._check(s, "keep_debug_clips", c.get("keep_debug_clips", False),
                    "Keep my last 20 voice commands for tuning (saved on this PC only, "
                    "in the Jarvis data folder, debug_clips)")
        ctk.CTkButton(s, text="Delete saved voice commands", width=220, **style.SECONDARY,
                      command=self._clear_debug_clips).pack(anchor="w", padx=8, pady=(2, 4))
        s = self._section(p, "Live voice mode (experimental)")
        self._check(s, "live_mode", c.get("live_mode", False),
                    "Live voice mode: talk with Gemini in real time (Google Gemini key only)",
                    help="live_mode")
        self._entry(s, "live_model", c.get("live_model", "gemini-3.8-live"), "Live model name", width=220)
        self._entry(s, "live_idle_seconds", c.get("live_idle_seconds", 20),
                    "End the Live conversation after this many quiet seconds (saves quota)", width=80)
        self._hw(s, "live_mode")

    def _volume_row(self, s):
        """Jarvis's voice volume: heard while dragging, saved on release (no Save needed), and kept in step
        with voice commands by _poll_meter."""
        ctk = self.ctk
        v = self._var("voice_volume", float(volume.clamp(self.cfg.get("voice_volume"))), "float")
        self._volume_dragging = False

        def make(r):
            box = ctk.CTkFrame(r, fg_color="transparent")
            sl = ctk.CTkSlider(box, from_=0, to=100, number_of_steps=20, variable=v, width=200,
                               command=self._volume_moved)
            sl.pack(side="left")
            sl.bind("<ButtonRelease-1>", lambda e: self._volume_released(), add="+")
            self.volume_label = ctk.CTkLabel(box, text=f"{int(v.get())} %", width=52, anchor="e")
            self.volume_label.pack(side="left", padx=(6, 0))
            return box
        self._field(s, "Jarvis's voice volume", make, hover=HOVER["voice_volume"])

    def _volume_moved(self, value):
        p = volume.clamp(value)
        self._volume_dragging = True
        self.vars["voice_volume"].set(p)
        self.volume_label.configure(text=f"{p} %")
        self.h.call("set_voice_volume", p, False)

    def _volume_released(self):
        self._volume_dragging = False
        p = volume.clamp(self.vars["voice_volume"].get())
        self.cfg["voice_volume"] = p
        self.h.call("set_voice_volume", p, True)

    def _size_row(self, s):
        """Settings > Look > Size: the pop-up shows at that size while dragging, saved on release (no Save needed)."""
        from .overlay import SIZES, clamp_size
        ctk = self.ctk
        v = self._var("overlay_size", float(clamp_size(self.cfg.get("overlay_size", 100))), "float")
        live = bool(self.h.get("set_panel_size"))

        def make(r):
            box = ctk.CTkFrame(r, fg_color="transparent")
            sl = ctk.CTkSlider(box, from_=SIZES[0], to=SIZES[1], number_of_steps=(SIZES[1] - SIZES[0]) // 5,
                               variable=v, width=200, command=self._size_moved)
            sl.pack(side="left")
            if live:
                sl.bind("<ButtonRelease-1>", lambda e: self._size_released(), add="+")
            self.size_label = ctk.CTkLabel(box, text=f"{int(v.get())} %", width=52, anchor="e")
            self.size_label.pack(side="left", padx=(6, 0))
            return box
        self._field(s, "Size of the on-screen panel", make, hover=HOVER["overlay_size"])

    def _size_moved(self, value):
        from .overlay import clamp_size
        p = clamp_size(value)
        self.size_label.configure(text=f"{p} %")
        if p != getattr(self, "_size_shown", None):     # the slider fires on every pixel; redraw per step
            self._size_shown = p
            self.h.call("set_panel_size", p, False)

    def _size_released(self):
        from .overlay import clamp_size
        p = clamp_size(self.vars["overlay_size"].get())
        self.cfg["overlay_size"] = p
        self.h.call("set_panel_size", p, True)

    def _sync_volume(self):
        """Show a volume a voice command set ("speak up") while this window is open."""
        live = self.h.call("voice_volume")
        if live is None or getattr(self, "_volume_dragging", False) or "voice_volume" not in self.vars:
            return
        live = volume.clamp(live)
        self.cfg["voice_volume"] = live
        if live != volume.clamp(self.vars["voice_volume"].get()):
            self.vars["voice_volume"].set(live)
            self.volume_label.configure(text=f"{live} %")

    def _wake_picker(self, p):
        from ..voice import wakewords
        ctk = self.ctk
        self.wake_choices = wakewords.choices()
        current = self.cfg.get("wake_model") or wakewords.DEFAULT
        if current not in self.wake_choices:
            current = wakewords.DEFAULT
        self.wake_var = self._var("wake_model", self.wake_choices[current])
        self.wake_menu = self._field(p, "Wake word (click Save after changing it)", lambda r: ctk.CTkOptionMenu(
            r, variable=self.wake_var, values=list(self.wake_choices.values()), width=260), hover=HOVER["wake_model"])
        ctk.CTkButton(p, text="Train a custom wake word (advanced)...", width=260, **style.SECONDARY,
                      command=self._train_guide).pack(anchor="w", padx=8, pady=(2, 4))

    def _refresh_wake_menu(self, select=None):
        from ..voice import wakewords
        self.wake_choices = wakewords.choices()
        self.wake_menu.configure(values=list(self.wake_choices.values()))
        if select in self.wake_choices:
            self.wake_var.set(self.wake_choices[select])
        elif self.wake_var.get() not in self.wake_choices.values():
            self.wake_var.set(self.wake_choices[wakewords.DEFAULT])

    def _train_guide(self):
        """A small window that walks through training on Google Colab and importing the result."""
        from ..voice import wakewords
        ctk = self.ctk
        top = ctk.CTkToplevel(self.win)
        top.title("Train a custom wake word")
        top.geometry("620x560")
        top.transient(self.win)
        box = ctk.CTkScrollableFrame(top, fg_color=style.CARD_BG)
        box.pack(fill="both", expand=True, padx=12, pady=12)
        ctk.CTkLabel(box, text="Train your own wake word", anchor="w",
                     font=style.font(ctk, 18, bold=True)).pack(fill="x", padx=8, pady=(8, 2))
        for line in wakewords.TRAINING_STEPS:
            self._label(box, line, wrap=560)
        self._label(box, "Tip: this is optional. \"Hey Jarvis\" stays available and is used automatically "
                         "if a trained model ever fails to load.", wrap=560, color="gray")
        status = ctk.CTkLabel(box, text="", anchor="w", justify="left", wraplength=560)

        def open_page():
            import webbrowser
            webbrowser.open(wakewords.COLAB_URL)

        def do_import():
            from tkinter import filedialog
            path = filedialog.askopenfilename(
                parent=top, title="Pick your trained wake word (.onnx)",
                filetypes=[("Wake word model", "*.onnx"), ("All files", "*.*")],
                initialdir=os.path.join(os.path.expanduser("~"), "Downloads"))
            if not path:
                return
            name, msg = wakewords.import_model(path)
            status.configure(text=msg)
            if name:
                self._refresh_wake_menu(select=name)

        def do_remove():
            key = label_to_key(self.wake_choices, self.wake_var.get())
            if not key or key == wakewords.DEFAULT:
                return status.configure(text="Pick a trained wake word in the list first (Hey Jarvis can't be removed).")
            wakewords.remove_model(key)
            self._refresh_wake_menu(select=wakewords.DEFAULT)
            status.configure(text=f"Removed \"{wakewords.nice_name(key)}\". Click Save to switch back to Hey Jarvis.")

        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=(12, 6))
        ctk.CTkButton(row, text="Open the training page", command=open_page).pack(side="left")
        ctk.CTkButton(row, text="Import a trained model...", command=do_import).pack(side="left", padx=8)
        ctk.CTkButton(row, text="Remove selected", command=do_remove, **style.SECONDARY).pack(side="left")
        status.pack(fill="x", padx=8, pady=4)

    def _pc(self, tab):
        ctk, c = self.ctk, self.cfg
        p = self._scroll(tab)
        s = self._section(p, "Weather")
        self._entry(s, "home_city", c["home_city"], "Home city (for the weather)", width=200)
        s = self._section(p, "App nicknames")
        self._label(s, "App nicknames: what you say, then the app name or path")
        self.aliases = _Rows(ctk, s, list(c["app_aliases"].items()), "browser", "Google Chrome")
        self.aliases.pack(fill="x", padx=8, pady=(4, 0))
        s = self._section(p, "Games")
        self._label(s, "Extra games (program names such as eldenring.exe, separated by commas)")
        self.games_box = ctk.CTkTextbox(s, height=60)
        self.games_box.pack(fill="x", padx=8, pady=(4, 0))
        self.games_box.insert("1.0", ", ".join(c["game_list"]))
        self._label(s, "Screenshots of games are set on the Screen & audio page.", color="gray60")

    # ---- notes
    def _fill_notes(self):
        ctk = self.ctk
        for w in self.notes_frame.winfo_children():
            w.destroy()
        try:
            from jarvis.pc import notes
            items = notes.load_notes()
        except Exception:
            self._empty(self.notes_frame, "Notes are not available.")
            return
        if not items:
            self._empty(self.notes_frame, 'No notes yet. Say "remember ..." to Jarvis.')
        for n in items:
            row = ctk.CTkFrame(self.notes_frame, fg_color=style.INNER_BG)
            row.pack(fill="x", pady=(0, 6))
            v = ctk.StringVar(value=n["text"])
            ctk.CTkEntry(row, textvariable=v).pack(side="left", fill="x", expand=True, padx=(10, 6), pady=8)
            ctk.CTkLabel(row, text=("SECRET (local only)  " if n.get("secret") else "")
                         + f'{n.get("scope", "global")}  {str(n.get("created", ""))[:10]}',
                         text_color=style.MUTED, font=style.font(ctk, style.HINT_SIZE),
                         width=130).pack(side="left")
            ctk.CTkButton(row, text="Delete", width=64, **style.DANGER_BUTTON,
                          command=lambda i=n["id"]: self._note_delete(i)).pack(side="right", padx=(4, 10))
            ctk.CTkButton(row, text="Save", width=56,
                          command=lambda i=n["id"], v=v: self._note_edit(i, v)).pack(side="right")

    def _empty(self, parent, text):
        """The grey line shown when a list has nothing in it yet."""
        self.ctk.CTkLabel(parent, text=text, anchor="w", text_color=style.MUTED).pack(fill="x", padx=8, pady=6)

    def _note_edit(self, nid, var):
        from jarvis.pc import notes
        if var.get().strip():
            notes.update_note(nid, var.get())
            self._say("Note updated.")

    def _note_delete(self, nid):
        from jarvis.pc import notes
        notes.delete_note(nid)
        self._fill_notes()

    # ---- what Jarvis knows (facts from "Learn about me"; pc code is reached only through self.h)
    def _knows(self, tab):
        """The "What Jarvis knows" list, on the Memory & privacy page (which scrolls)."""
        ctk = self.ctk
        tab = self._section(tab, "What Jarvis knows")
        self.knows_state = ctk.CTkLabel(tab, text="", anchor="w", justify="left", wraplength=640)
        self.knows_state.pack(fill="x", padx=8, pady=(6, 0))
        learn = self.vars.get("learn_about_me")
        if learn is not None:            # follows the Learn about me switch, before Save too
            learn.trace_add("write", lambda *_: self._knows_state_text())
        self._knows_state_text()
        self.knows_frame = ctk.CTkFrame(tab, fg_color="transparent")
        self.knows_frame.pack(fill="x", padx=8, pady=4)
        self.knows_forget_btn = ctk.CTkButton(tab, text="Forget everything", width=140, **style.DANGER_BUTTON,
                                              command=self._knows_forget_all)
        self.knows_forget_btn.pack(anchor="w", padx=8, pady=(0, 4))
        self._fill_knows()

    def _knows_state_text(self):
        learn = self.vars.get("learn_about_me")
        on = bool(learn.get()) if learn is not None else bool(self.cfg.get("learn_about_me", False))
        self.knows_state.configure(text=(
            "Learn about me is ON: Jarvis picks up lasting facts from what you say." if on else
            "Learn about me is OFF: Jarvis isn't learning anything new.")
            + " Switch it on or off with the Learn about me switch above. Changes in this list are "
              "saved straight away.")

    def _fill_knows(self):
        ctk = self.ctk
        for w in self.knows_frame.winfo_children():
            w.destroy()
        facts = self.h.call("profile_facts", default=None)
        if facts is None:
            self._empty(self.knows_frame, "This list is not available.")
            self.knows_forget_btn.configure(state="disabled")
            return
        self.knows_forget_btn.configure(state="normal" if facts else "disabled")
        if not facts:
            self._empty(self.knows_frame, "Jarvis hasn't learned anything about you yet.")
        # "All games" facts first, then each game's facts together; the game box can be typed in
        games = [ALL_GAMES] + sorted({f["game"] for f in facts if f.get("game")}, key=str.lower)
        for f in sorted(facts, key=lambda f: (str(f.get("game") or "").lower(), int(f.get("id", 0)))):
            row = ctk.CTkFrame(self.knows_frame, fg_color=style.INNER_BG)
            row.pack(fill="x", pady=(0, 6))
            v = ctk.StringVar(value=f["text"])
            ctk.CTkEntry(row, textvariable=v).pack(side="left", fill="x", expand=True, padx=(8, 4), pady=6)
            g = ctk.StringVar(value=f.get("game") or ALL_GAMES)
            ctk.CTkComboBox(row, values=games, variable=g, width=130).pack(side="left", padx=2)
            ctk.CTkLabel(row, text=str(f.get("learned", ""))[:10], width=80, text_color=style.MUTED,
                         font=style.font(ctk, style.HINT_SIZE)).pack(side="left")
            ctk.CTkButton(row, text="Save", width=56,
                          command=lambda i=f["id"], v=v, g=g: self._knows_edit(i, v, g)).pack(side="left", padx=2)
            ctk.CTkButton(row, text="Delete", width=56, **style.DANGER_BUTTON,
                          command=lambda i=f["id"]: self._knows_delete(i)).pack(side="left", padx=(2, 8))

    def _knows_edit(self, fid, var, game_var=None):
        game = () if game_var is None else (
            "" if game_var.get().strip().lower() in ("", ALL_GAMES.lower()) else game_var.get().strip(),)
        problem = self.h.call("profile_update", fid, var.get(), *game, default="Could not save that.")
        self._say(problem or "Saved.")
        self._fill_knows()

    def _knows_delete(self, fid):
        self.h.call("profile_delete", fid)
        self._say("Deleted.")
        self._fill_knows()

    def _knows_forget_all(self):
        if not self._ask_yes("Forget everything?", "Are you sure? Jarvis will forget everything it has learned "
                                                   "about you. This can't be undone."):
            return
        n = self.h.call("profile_forget_all", default=0) or 0
        self._say(f"Forgot {n} thing{'s' if n != 1 else ''}.")
        self._fill_knows()

    def _ask_yes(self, title, text):
        return self._dialog(title, text, buttons=("Yes", "No")) == "Yes"

    # ---- routines
    def _routines(self, tab):
        ctk = self.ctk
        self.routines_frame = ctk.CTkScrollableFrame(tab, height=240, fg_color="transparent")
        self.routines_frame.pack(fill="both", expand=True)
        self.new_steps = []
        box = self._section(tab, "New routine")
        box.master.pack_configure(pady=(8, 0))
        self.rname = ctk.CTkEntry(box, placeholder_text="Name, for example gaming mode")
        self.rname.pack(fill="x", padx=8, pady=(4, 6))
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=8)
        names = self.h.call("tool_names", default=None) or []
        self.rtool = ctk.CTkComboBox(row, values=names or [""], width=200)
        self.rtool.set(names[0] if names else "")
        self.rtool.pack(side="left")
        self.rargs = ctk.CTkEntry(row, placeholder_text="options, for example level=40")
        self.rargs.pack(side="left", fill="x", expand=True, padx=8)
        ctk.CTkButton(row, text="Add step", width=80, command=self._add_step, **style.SECONDARY).pack(side="left")
        self.rsteps = ctk.CTkLabel(box, text="No steps yet.", anchor="w", justify="left", wraplength=640,
                                   text_color=style.MUTED)
        self.rsteps.pack(fill="x", padx=8, pady=(6, 0))
        ctk.CTkButton(box, text="Save routine", width=120, command=self._save_routine).pack(anchor="w", padx=8, pady=6)
        self._fill_routines()

    def _fill_routines(self):
        ctk = self.ctk
        for w in self.routines_frame.winfo_children():
            w.destroy()
        try:
            from jarvis.pc import routines
            data = routines.load_routines()
        except Exception:
            self._empty(self.routines_frame, "Routines are not available.")
            return
        if not data:
            self._empty(self.routines_frame, 'No routines yet. Make one below, or say "create a routine called ...".')
        for name, r in data.items():
            row = ctk.CTkFrame(self.routines_frame, fg_color=style.CARD_BG)
            row.pack(fill="x", pady=(0, 6), padx=4)
            steps = "; ".join(s["tool"].replace("_", " ") + (f" {s['args']}" if s.get("args") else "")
                              for s in r.get("steps", []))
            ctk.CTkLabel(row, text=f"{name}: {steps}", anchor="w", justify="left",
                         wraplength=420).pack(side="left", padx=12, pady=10)
            v = ctk.BooleanVar(value=bool(r.get("skip_confirm")))
            ctk.CTkButton(row, text="Delete", width=64, **style.DANGER_BUTTON,
                          command=lambda n=name: self._routine_delete(n)).pack(side="right", padx=(4, 10))
            ctk.CTkSwitch(row, text="Run without asking", variable=v, onvalue=True, offvalue=False,
                          command=lambda n=name, v=v: self._skip(n, v)).pack(side="right", padx=8)

    def _skip(self, name, var):
        from jarvis.pc import routines
        data = routines.load_routines()
        if name in data:
            data[name]["skip_confirm"] = bool(var.get())
            routines.save_routines(data)

    def _routine_delete(self, name):
        from jarvis.pc import routines
        data = routines.load_routines()
        data.pop(name, None)
        routines.save_routines(data)
        self._fill_routines()

    def _add_step(self):
        tool = self.rtool.get().strip()
        args, err = parse_args_text(self.rargs.get())
        if not tool:
            return self._say("Pick a tool for the step.")
        if err:
            return self._say(err)
        self.new_steps.append({"tool": tool, "args": args})
        self.rsteps.configure(text="Steps: " + "; ".join(
            f"{i}. {s['tool']} {s['args'] or ''}".strip() for i, s in enumerate(self.new_steps, 1)))
        self.rargs.delete(0, "end")

    def _save_routine(self):
        name = self.rname.get().strip()
        if not name or not self.new_steps:
            return self._say("A routine needs a name and at least one step.")
        from jarvis.pc import routines
        data = routines.load_routines()
        old = routines.find_name(data, name)
        skip = data[old].get("skip_confirm", False) if old else False
        data[old or name] = {"steps": list(self.new_steps), "skip_confirm": skip}
        routines.save_routines(data)
        self.new_steps = []
        self.rsteps.configure(text="No steps yet.")
        self.rname.delete(0, "end")
        self._fill_routines()
        self._say("Routine saved.")

    # ---- Google Calendar and ClickUp (Stage A5)
    def _integrations(self, tab):
        ctk, c = self.ctk, self.cfg
        page = self._scroll(tab)
        p = self._section(page, "Google Calendar")
        self._label(p, "When it's on, Jarvis can read and add events, and the 'Daily brief' greeting mentions "
                       "today's.", color="gray60")
        self._check(p, "calendar_enabled", c.get("calendar_enabled", False), "Use Google Calendar")
        self._check(p, "calendar_headsup", c.get("calendar_headsup", False),
                    "Heads-up: Jarvis says when an event is about to start (it only reads the title out)")
        self._entry(p, "calendar_headsup_minutes", c.get("calendar_headsup_minutes", 10),
                    "Minutes before the event", width=60)
        self.gcal_status = self._label(p, "")
        row = ctk.CTkFrame(p, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=4)
        ctk.CTkButton(row, text="Setup guide", width=110, command=self._gcal_guide,
                      **style.SECONDARY).pack(side="left")
        ctk.CTkButton(row, text="1. Choose credentials.json", width=190,
                      command=self._gcal_pick).pack(side="left", padx=8)
        ctk.CTkButton(row, text="2. Connect Google account", width=190,
                      command=self._gcal_connect).pack(side="left")
        ctk.CTkButton(p, text="Disconnect Google", width=150, **style.SECONDARY,
                      command=self._gcal_disconnect).pack(anchor="w", padx=8, pady=(2, 4))
        self._gcal_refresh()

        p = self._section(page, "ClickUp")
        self._label(p, "When it's on, Jarvis can list and add tasks, and the 'Daily brief' mentions today's.",
                    color="gray60")
        self._check(p, "clickup_enabled", c.get("clickup_enabled", False), "Use ClickUp")
        self._check(p, "clickup_headsup", c.get("clickup_headsup", False),
                    "Heads-up: Jarvis says when one of your tasks is almost due (only tasks with a due time; "
                    "it only reads the name out)")
        self._entry(p, "clickup_headsup_minutes", c.get("clickup_headsup_minutes", 30),
                    "Minutes before the task is due", width=60)
        self.cu_status = self._label(p, "")
        row = ctk.CTkFrame(p, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=4)
        self.cu_entry = ctk.CTkEntry(row, show="*", width=300,
                                     placeholder_text="Paste your ClickUp token (starts with pk_)")
        self.cu_entry.pack(side="left")
        ctk.CTkButton(row, text="Connect", width=90, command=self._cu_connect).pack(side="left", padx=8)
        ctk.CTkButton(row, text="Disconnect", width=90, **style.SECONDARY,
                      command=self._cu_disconnect).pack(side="left")
        self._label(p, "Where to get the token: in ClickUp click your avatar (bottom left) > Settings > "
                       "Apps > API Token > Generate, then Copy.", color="gray60")
        self.cu_lists = {}                      # label -> list dict
        self.cu_team = c.get("clickup_team_id", "")
        cur = c.get("clickup_list_name") or "(connect first)"
        self.cu_list_var = ctk.StringVar(value=cur)
        self.cu_menu = self._field(p, "List for new tasks", lambda r: ctk.CTkOptionMenu(
            r, variable=self.cu_list_var, values=[cur], width=260), hover=HOVER["cu_list"])
        self._cu_refresh()

        self._spotify_section(self._section(page, "Spotify (Premium)"), c)

        p = self._section(page, "OBS (\"Jarvis, clip that\")")
        self._label(p, "Saves the last stretch of gameplay as a video using OBS's Replay Buffer. In OBS: "
                       "Settings > Output > Replay Buffer > tick 'Enable Replay Buffer'; then Tools > WebSocket "
                       "Server Settings > tick 'Enable WebSocket server' and click 'Show Connect Info' for the "
                       "port and password.", color="gray60", wrap=640)
        self._hw(p, "obs")
        self._entry(p, "obs_port", c.get("obs_port", 4455), "OBS WebSocket port", width=90)
        self.obs_status = self._label(p, "")
        row = ctk.CTkFrame(p, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=4)
        self.obs_entry = ctk.CTkEntry(row, show="*", width=300,
                                      placeholder_text="OBS WebSocket password (leave empty if none)")
        self.obs_entry.pack(side="left")
        ctk.CTkButton(row, text="Save password", width=110, command=self._obs_save).pack(side="left", padx=8)
        ctk.CTkButton(row, text="Test OBS", width=90, command=self._obs_test, **style.SECONDARY).pack(side="left")
        self._obs_refresh()

    def _obs_refresh(self):
        from jarvis.pc import obs_clip
        self.obs_status.configure(text="Password saved." if obs_clip.get_password() else "No password saved.")

    def _obs_save(self):
        from jarvis.pc import obs_clip
        pw = self.obs_entry.get().strip()
        if pw:
            obs_clip.set_password(pw)
        else:
            obs_clip.clear_password()
        self.obs_entry.delete(0, "end")
        self._obs_refresh()
        self._say("OBS password saved." if pw else "OBS password removed.")

    def _obs_test(self):
        from jarvis.pc import obs_clip
        try:
            port = int(str(self.vars["obs_port"].get()).strip())
        except ValueError:
            return self._say("The OBS port must be a number (usually 4455).")
        self._say("Checking OBS...")

        def work():
            try:
                with obs_clip.ObsClient(port, obs_clip.get_password()) as obs:
                    on = obs.request("GetReplayBufferStatus").get("outputActive")
                msg = ("OBS is connected and the Replay Buffer is running. 'Clip that' is ready." if on else
                       "OBS is connected, but the Replay Buffer is off. Click 'Start Replay Buffer' in OBS.")
            except obs_clip.ObsError as e:
                msg = str(e)
            except Exception:
                log.exception("OBS test failed")
                msg = "Couldn't test OBS. Details are in the log."
            self._later(lambda: self._say(msg))
        threading.Thread(target=work, daemon=True).start()

    def _later(self, fn):
        try:
            self.win.after(0, fn)
        except Exception:
            pass

    def _gcal_refresh(self):
        from jarvis.pc import google_calendar as g
        if g.is_connected():
            t = "Connected."
        elif g.has_credentials():
            t = "credentials.json is in place. Next: Connect Google account."
        else:
            t = "Not set up. Open the Setup guide (about 10 minutes, once)."
        self.gcal_status.configure(text=t)

    def _gcal_guide(self):
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        try:
            os.startfile(os.path.join(root, "GOOGLE_CALENDAR_SETUP.md"))
        except Exception:
            log.exception("could not open the calendar guide")
            self._say("Open GOOGLE_CALENDAR_SETUP.md in the Jarvis folder.")

    def _gcal_pick(self):
        from tkinter import filedialog
        from jarvis.pc import google_calendar as g
        path = filedialog.askopenfilename(parent=self.win, title="Choose credentials.json",
                                          filetypes=[("JSON", "*.json"), ("All files", "*.*")])
        if not path:
            return
        err = g.import_credentials(path)
        self._say(err or "credentials.json saved. Now click Connect Google account.")
        self._gcal_refresh()

    def _gcal_connect(self):
        from jarvis.pc import google_calendar as g
        if not g.has_credentials():
            return self._say("Choose your credentials.json first.")
        self._say("Your browser will open. Sign in to Google and click Allow (you have 5 minutes).")

        def work():
            err = g.connect()

            def done():
                if not err:
                    self.vars["calendar_enabled"].set(True)
                self._say(err or "Google Calendar connected. Click Save.")
                self._gcal_refresh()
            self._later(done)
        threading.Thread(target=work, daemon=True).start()

    def _gcal_disconnect(self):
        from jarvis.pc import google_calendar as g
        g.disconnect()
        self.vars["calendar_enabled"].set(False)
        self._gcal_refresh()
        self._say("Google Calendar disconnected. Click Save.")

    def _cu_refresh(self):
        from jarvis.pc import clickup as cu
        self.cu_status.configure(text="Connected." if cu.get_token() and self.cu_team else "Not set up.")

    def _cu_connect(self):
        from jarvis.pc import clickup as cu
        token = secrets.clean_key(self.cu_entry.get()) or cu.get_token() or ""
        if not cu.looks_like_token(token):
            return self._say("Paste your ClickUp token first (it starts with pk_).")
        self._say("Checking the token with ClickUp...")

        def work():
            try:
                client = cu.Client(token)
                teams = client.teams()
                if not teams:
                    raise cu.ClickUpError("That token has no ClickUp workspace.")
                team = teams[0]
                lists = client.lists(team["id"])
                err = ""
            except cu.ClickUpError as e:
                err, team, lists = str(e), None, []
            except Exception:
                log.exception("ClickUp connect failed")
                err, team, lists = "Couldn't connect to ClickUp. Details are in the log.", None, []
            self._later(lambda: self._cu_connected(token, err, team, lists))
        threading.Thread(target=work, daemon=True).start()

    def _cu_connected(self, token, err, team, lists):
        from jarvis.pc import clickup as cu
        if err:
            return self._say(err)
        cu.set_token(token)
        self.cu_entry.delete(0, "end")
        self.cu_team = team["id"]
        self.cu_lists = {f"{li['name']}  ({li['where']})": li for li in lists}
        labels = list(self.cu_lists) or ["(no lists found)"]
        self.cu_menu.configure(values=labels)
        keep = next((lab for lab, li in self.cu_lists.items()
                     if li["id"] == self.cfg.get("clickup_list_id")), labels[0])
        self.cu_list_var.set(keep)
        self.vars["clickup_enabled"].set(True)
        self._cu_refresh()
        self._say(f"Connected to the {team['name']} workspace. Pick a list, then click Save.")

    def _cu_disconnect(self):
        from jarvis.pc import clickup as cu
        cu.disconnect()
        self.cu_team = ""
        self.cu_lists = {}
        self.vars["clickup_enabled"].set(False)
        self._cu_refresh()
        self._say("ClickUp disconnected. Click Save.")

    def _spotify_section(self, p, c):
        from jarvis.pc import spotify as sp
        self.sp_status = self._label(p, "")
        self._entry(p, "spotify_client_id", c.get("spotify_client_id", ""),
                    "Your own Spotify Client ID (optional; leave empty to use the built-in one)")
        row = self.ctk.CTkFrame(p, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=4)
        self.ctk.CTkButton(row, text="Connect Spotify", width=130, command=self._sp_connect).pack(side="left")
        self.ctk.CTkButton(row, text="Disconnect", width=90, **style.SECONDARY,
                           command=self._sp_disconnect).pack(side="left", padx=8)
        self._label(p, "Connect opens your browser once to log in to Spotify. Using your own Client ID: at "
                       "developer.spotify.com > Dashboard > Create app, tick 'Web API', and add this Redirect "
                       f"URI: {sp.REDIRECT_URI}", color="gray60", wrap=640)
        self._sp_refresh()

    def _sp_refresh(self):
        from jarvis.pc import spotify as sp
        if sp.get_refresh_token():
            txt = "Connected."
        elif not sp.client_id({"spotify_client_id": self.vars["spotify_client_id"].get()}):
            txt = "Not set up. Paste a Client ID, then click Connect Spotify."
        else:
            txt = "Not connected."
        self.sp_status.configure(text=txt)

    def _sp_connect(self):
        from jarvis.pc import spotify as sp
        cid = sp.client_id({"spotify_client_id": self.vars["spotify_client_id"].get()})
        if not cid:
            return self._say("Paste a Spotify Client ID first.")
        self._say("Log in to Spotify in the browser window that just opened...")

        def work():
            try:
                msg = sp.connect(cid) + " Click Save."
            except sp.SpotifyError as e:
                msg = str(e)
            except Exception:
                log.exception("Spotify connect failed")
                msg = "Couldn't connect to Spotify. Details are in the log."
            self._later(lambda: (self._say(msg), self._sp_refresh()))
        threading.Thread(target=work, daemon=True).start()

    def _sp_disconnect(self):
        from jarvis.pc import spotify as sp
        sp.disconnect()
        self._sp_refresh()
        self._say("Spotify disconnected.")

    def _linked(self, tab):
        from .linked_pcs_page import LinkedPage
        self.linked_page = LinkedPage(self, tab)

    def _minecraft(self, tab):
        ctk = self.ctk
        p = self._section(self._scroll(tab), "Coming later")
        for text in ("Minecraft mode", "Waypoints"):
            self._field(p, text, lambda r: ctk.CTkSwitch(r, text="", state="disabled", width=46))
        self._field(p, "Minecraft folder (override)", lambda r: ctk.CTkEntry(
            r, state="disabled", width=260, placeholder_text="Not available yet"))

    def _about(self, tab):
        try:
            from jarvis import __version__ as ver
        except Exception:
            ver = "dev"
        page = self._scroll(tab)
        p = self._section(page, "Version and logs")
        self._label(p, f"Jarvis version {ver}", bold=True)
        self.log_dir = str(paths.data_dir() / "logs")
        self._label(p, f"Log files: {self.log_dir}")
        self.ctk.CTkButton(p, text="Open logs folder", command=self._open_logs, **style.SECONDARY
                           ).pack(anchor="w", padx=8, pady=6)
        p = self._section(page, "Updates")
        self.upd_label = self._label(p, "New versions come from the Jarvis page on GitHub. "
                                        "Nothing is installed until you click Update.")
        self.upd_check_btn = self.ctk.CTkButton(p, text="Check for updates", width=150, command=self._upd_check)
        self.upd_check_btn.pack(anchor="w", padx=8, pady=6)
        self.upd_box = self.ctk.CTkFrame(p, fg_color="transparent", height=1)
        self.upd_box.pack(fill="x")
        self.upd_info = None
        p = self._section(page, "Tests that still need a real PC")
        self._label(p, "Things the automated tests can't check (talking to Jarvis, two PCs, and so on), "
                       "with step-by-step instructions anyone can follow. Same as the \"?\" at the bottom left.")
        self.ctk.CTkButton(p, text="Show tests to run", width=150, **style.SECONDARY,
                           command=self.show_manual_tests).pack(anchor="w", padx=8, pady=6)
        p = self._section(page, "What your PC needs")
        for what, needs in HARDWARE_SUMMARY:
            self._label(p, f"- {what}: {needs}", wrap=640)
        found = self.h.call("update_info")
        if found:
            self._upd_show(found)

    # ---- updates
    def _upd_check(self):
        from jarvis.core import updater
        self.upd_label.configure(text="Checking GitHub for a new version...")
        self.upd_check_btn.configure(state="disabled")

        def work():
            try:
                info = updater.check()
                msg = None if info else f"You have the latest version ({updater.current_version()})."
            except updater.UpdateError as e:
                info, msg = None, str(e)
            except Exception:
                log.exception("update check failed")
                info, msg = None, "Couldn't check for updates. Details are in the log."

            def done():
                self.upd_check_btn.configure(state="normal")
                if info:
                    self._upd_show(info)
                else:
                    self.upd_label.configure(text=msg)
            self._later(done)
        threading.Thread(target=work, daemon=True).start()

    def _upd_show(self, info):
        from jarvis.core import updater
        self.upd_info = info
        for w in self.upd_box.winfo_children():
            w.destroy()
        self.upd_label.configure(text=f"Version {info.version} is available (you have {updater.current_version()}).")
        self._label(self.upd_box, "What changed:")
        box = self.ctk.CTkTextbox(self.upd_box, height=140, wrap="word")
        box.pack(fill="x", padx=8, pady=4)
        box.insert("1.0", (info.notes or "(no description)")[:4000])
        box.configure(state="disabled")
        why = updater.why_cant_update()
        self.upd_btn = self.ctk.CTkButton(self.upd_box, text=f"Update to {info.version}", width=150,
                                          command=self._upd_install, state="disabled" if why else "normal")
        self.upd_btn.pack(anchor="w", padx=8, pady=6)
        if why:
            self._label(self.upd_box, why, color="orange")

    def _upd_install(self):
        from jarvis.core import updater
        info = self.upd_info
        if not info or not self._ask_yes(
                "Update Jarvis", f"Update to version {info.version}?\n\nJarvis will close, install the update "
                "and start again (a small window shows the progress). Your settings, notes and keys are kept."):
            return
        self.upd_btn.configure(state="disabled")
        self.upd_check_btn.configure(state="disabled")

        def progress(n, total):
            txt = f"Downloading... {n * 100 // total}%" if total else f"Downloading... {n // 1024} KB"
            self._later(lambda: self.upd_label.configure(text=txt))

        def work():
            try:
                folder = updater.download(info, updater.work_dir(), progress=progress)
                msg = "Download checked. Closing Jarvis to install the update..."
            except updater.UpdateError as e:
                folder, msg = None, str(e)
            except Exception:
                log.exception("update download failed")
                folder, msg = None, "The update failed. Details are in the log."

            def done():
                self.upd_label.configure(text=msg)
                if folder:
                    self.h.call("install_update", folder)
                else:
                    self.upd_btn.configure(state="normal")
                    self.upd_check_btn.configure(state="normal")
            self._later(done)
        threading.Thread(target=work, daemon=True).start()

    # ---- actions
    def _say(self, text):
        self.status.configure(text=text)

    def show_manual_tests(self):
        """The "?" button: the list of tests to run on a real PC (MANUAL_TESTS.md)."""
        from . import manual_tests
        try:
            return manual_tests.open_window(self.ctk, self.win, env_fn=self.h.get("self_check_env"))
        except Exception:
            log.exception("could not show the test list")
            self._say("Couldn't open the test list. Open MANUAL_TESTS.md in the Jarvis folder instead.")

    def show_feedback(self):
        """The "Send feedback" button: a filled-in GitHub issue or text to copy (see feedback_window)."""
        from . import feedback_window
        try:
            return feedback_window.open_window(self.ctk, self.win)
        except Exception:
            log.exception("could not open the feedback window")
            self._say("Couldn't open the feedback window. Details are in the log.")

    def _open_logs(self):
        try:
            os.makedirs(self.log_dir, exist_ok=True)
            os.startfile(self.log_dir)
        except Exception:
            log.exception("could not open logs folder")

    def _test_key(self):
        key = secrets.clean_key(self.key_entry.get()) or secrets.get_api_key() or ""
        if not key:
            return self._say("Paste a key first.")
        ok, msg = self.h.call("test_key", key, default=(False, "Could not test the key."))
        self._say(("Key works. " if ok else "Key problem: ") + str(msg))

    def _test_wake(self):
        self.wake_label.configure(text="Say your wake word now (10 seconds)...")
        self.h.call("test_wake")

    def wake_result(self, text):
        """The app calls this (from any thread) with the outcome of the wake word test."""
        try:
            self.win.after(0, lambda: self.wake_label.configure(text=text))
        except Exception:
            pass

    def _clear_debug_clips(self):
        from ..voice import debug_clips
        n = debug_clips.clear()
        self._say(f"Deleted {n} saved voice command{'s' if n != 1 else ''}.")

    def _clear_history(self):
        self.h.call("clear_history")
        self._say("History cleared.")

    def show_page(self, name):
        """Show one sidebar page and mark its button."""
        self._ensure_page(name)
        if self.page and self.page != name:
            self.pages[self.page].pack_forget()
        if self.page != name:
            self.pages[name].pack(fill="both", expand=True)
        self.page = name
        for n, b in self.page_buttons.items():
            b.configure(fg_color=style.SELECTED_BG if n == name else "transparent",
                        font=style.font(self.ctk, bold=n == name))
            self._page_marks[n].configure(fg_color=style.ACCENT if n == name else "transparent")
        self._on_voice_tab = name == "Voice"
        if self._on_voice_tab and self._meter_job is None:
            self._poll_meter()

    def _search(self):
        """Search box: dim pages without a match, light up matching labels, jump to the first match."""
        for w, color in self._lit:
            try:
                w.configure(text_color=color)
            except Exception:
                pass
        self._lit = []
        query = self.search_var.get()
        if query.strip():
            self._ensure_all()
        hits = find_settings(self.search_index, query)
        pages = {page for page, _ in hits}
        for n, b in self.page_buttons.items():
            grey = n in PLACEHOLDER_PAGES or (query.strip() and n not in pages)
            b.configure(text_color=style.MUTED if grey else style.TEXT)
        if not query.strip():
            return self.search_info.configure(text="")
        self.search_info.configure(text=f"{len(hits)} match{'es' if len(hits) != 1 else ''}"
                                        if hits else "Nothing found")
        if not hits:
            return
        hit_set = set(hits)
        for entry, w in zip(self.search_index, self._search_widgets):
            if w is not None and entry in hit_set:
                try:
                    self._lit.append((w, w.cget("text_color")))
                    w.configure(text_color=style.ACCENT_TEXT)
                except Exception:
                    pass
        if self.page not in pages:
            self.show_page(hits[0][0])

    def _poll_meter(self):
        if not self._on_voice_tab:
            self._meter_job = None
            return
        lvl = self.h.call("mic_level", default=0.0) or 0.0
        self._sync_volume()
        try:
            self.meter.set(max(0.0, min(1.0, float(lvl))))
            self._meter_job = self.win.after(100, self._poll_meter)
        except Exception:
            self._meter_job = None

    def collect_form(self) -> dict:
        self._ensure_all()
        labelled = {"personality": PERSONALITY_LABELS, "reply_mode": REPLY_LABELS,
                    "history_mode": HISTORY_LABELS, "startup_greeting": GREETING_LABELS,
                    "theme": THEME_LABELS, "orb_side": ORB_SIDE_LABELS, "settings_theme": SETTINGS_THEME_LABELS, "auto_look": AUTO_LOOK_LABELS,
                    "wake_model": getattr(self, "wake_choices", {})}
        form = {}
        for k, v in self.vars.items():
            val = v.get()
            if k in labelled:
                val = label_to_key(labelled[k], val)
            elif k in ("mic_device", "speaker_device") and val == DEFAULT_DEVICE:
                val = ""
            form[k] = val
        form["daily_limits"] = {m: v.get() for m, v in self.limit_vars.items() if v.get().strip()}
        form["app_aliases"] = self.aliases.values()
        form["game_list"] = parse_list(self.games_box.get("1.0", "end"))
        form["never_screenshot"] = parse_list(self.never_box.get("1.0", "end"))
        form["virtual_inputs"] = getattr(self, "virtual_inputs", [])
        if hasattr(self, "cu_list_var"):
            form["clickup_team_id"] = self.cu_team
            li = self.cu_lists.get(self.cu_list_var.get())
            if li:
                form["clickup_list_id"], form["clickup_list_name"] = li["id"], li["name"]
            elif not self.cu_team:
                form["clickup_list_id"] = form["clickup_list_name"] = ""
        return form

    def save(self):
        self._sync_volume()                      # a voice command may have changed it since the page was shown
        cfg, errors = build_cfg(self.cfg, self.collect_form())
        if errors:
            return self._say(errors[0])
        key = secrets.clean_key(self.key_entry.get())
        if key:
            if not secrets.looks_like_key(key):
                from jarvis import __version__
                return self._say("The Gemini key box (AI page) has something that isn't "
                                 "a key in it. Clear that box, or paste the key again, then Save. "
                                 f"(Jarvis {__version__})")
            secrets.set_api_key(key)
            self.key_entry.delete(0, "end")
            self._gemini_typed = ""
            self.key_status.configure(text=mask_key(key))
        if hasattr(self, "prov_list"):
            self._prov_sync()
            for e in self.prov_list:
                if e.get("kind") != "gemini" and e.get("enabled") and not e.get("models"):
                    return self._say(f"Type at least one model name for {e['name']} (Test key lists them).")
            kept = {e["id"] for e in self.prov_list}
            for e in self.cfg.get("providers") or []:
                if e["id"] not in kept and e.get("kind") != "gemini":
                    secrets.delete_provider_key(e["id"])     # removed provider: forget its key
            # a Gemini card added only to hold the key box is saved once the user switches it on
            cfg["providers"] = [{k: v for k, v in e.items() if k != "placeholder"} for e in self.prov_list
                                if not (e.get("placeholder") and not e.get("enabled"))]
            for pid, k in self.prov_keys.items():
                secrets.set_provider_key(pid, k)
            for row in self.prov_rows:
                if "key" in row:
                    row["key"].delete(0, "end")
            self.prov_keys.clear()
        mic_changed = cfg["mic_device"] != self.cfg.get("mic_device")
        look_changed = settings_themes.normalize(cfg.get("settings_theme")) != self.look
        config.save(cfg)
        self.cfg = cfg
        self.h.call("apply", cfg)
        if mic_changed:
            self.h.call("reopen_mic")
        self.result = cfg
        if look_changed:
            self.restyle()
        self._say("Saved.")

    def restyle(self):
        """Redraw this window in the theme saved in self.cfg, on the same page, without closing it.

        The new look is built in a hidden frame with only the page you're on, then swapped in at once
        (rebuilding all 12 pages on the visible window took seconds and painted bit by bit). The other
        pages are built one at a time afterwards, or straight away when clicked, searched or saved."""
        page = self.page if self.page in PAGES else PAGES[0]
        for job in (self._meter_job, self._pending_job):
            if job is not None:
                try:
                    self.win.after_cancel(job)
                except Exception:
                    pass
        self._on_voice_tab, self._meter_job, self._pending_job = False, None, None
        old = self.shell
        self.look = settings_themes.apply(self.cfg.get("settings_theme"))
        style.apply_theme(self.ctk)
        self.vars, self.search_index, self._search_widgets, self._lit = {}, [], [], []
        self._building, self.page, self._pending = None, None, []
        self._build(only=page)                          # not packed yet, so nothing shows half-drawn
        self.win.configure(fg_color=style.WINDOW_BG)
        old.destroy()
        self.shell.pack(fill="both", expand=True)
        if self._pending:
            self._pending_job = self.win.after(200, self._build_next_pending)

    def _on_unmap(self, event=None):
        """Minimized with "Minimize to the tray" on (saved setting): hide the window so it leaves the taskbar.
        The tray's Open settings brings it back (show() -> deiconify)."""
        if event is not None and event.widget is not self.win:
            return                                   # a child widget was hidden, not the window
        if not self.cfg.get("minimize_to_tray"):
            return
        try:
            if self.win.state() == "iconic":
                self.win.after(0, self.win.withdraw)
        except Exception:
            log.exception("minimize to tray")

    def close(self):
        self._on_voice_tab = False
        if self._pending_job is not None:
            try:
                self.win.after_cancel(self._pending_job)
            except Exception:
                pass
            self._pending_job = None
        try:
            self.win.destroy()
        except Exception:
            pass

    def show(self):
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()
