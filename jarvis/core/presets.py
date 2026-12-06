"""Settings presets: one click in Settings > General sets several options at once.

A preset only fills in the settings window; nothing changes until the user clicks Save (Cancel undoes it).
Presets touch only the options in KEYS. They never touch keys, mics, voices, names, personality,
confirmations or the never-screenshot list, and there is no voice command for them (the safety rules
forbid changing screenshot settings by voice).

The user's own presets live in %APPDATA%/Jarvis/presets.json as {name: {setting: value}}.
"""
import json
import logging
from dataclasses import dataclass

from . import config, paths
from .safe_text import safe_line

log = logging.getLogger(__name__)

# Everything a preset may change, in the order the "what changes" list shows them.
KEYS = ("stt_gpu", "stt_model", "reply_mode", "auto_look", "history_mode", "learn_about_me",
        "smart_tools", "live_mode", "theme")

# Names shown in the "what changes" list (the same words as the settings themselves, shortened).
NAMES = {
    "stt_gpu": "Hearing on the graphics card",
    "stt_model": "Speech recognition model",
    "reply_mode": "How Jarvis replies",
    "auto_look": "Screenshots with questions",
    "history_mode": "Conversation history",
    "learn_about_me": "Learn about me",
    "smart_tools": "Smart tools",
    "live_mode": "Live voice mode",
    "theme": "Look of the on-screen panel",
}

RESTART_KEYS = ("stt_gpu", "stt_model")   # these settings only take effect after a restart
MAX_USER = 12
NAME_LIMIT = 30


@dataclass(frozen=True)
class Preset:
    id: str
    name: str
    about: str
    hardware: str     # shown on the card, per the "say what hardware an option needs" rule
    settings: dict
    gpu: bool = False  # True = needs a graphics card (the tag is shown as a warning)


NO_GPU = "No graphics card needed"

BUILT_IN = (
    Preset("default", "Default", "Jarvis as it comes. Good on most PCs.", NO_GPU,
           {k: config.DEFAULTS[k] for k in KEYS}),
    Preset("gaming", "Gaming", "Leaves the graphics card to your game. Spoken answers, screen stays clear.",
           NO_GPU, {"stt_gpu": False, "reply_mode": "spoken", "auto_look": "games"}),
    Preset("best", "Best quality", "Sharper hearing, run on your graphics card.",
           "Needs a graphics card", {"stt_gpu": True, "stt_model": "small.en", "reply_mode": "both"}, gpu=True),
    Preset("light", "Light PC", "Smallest, fastest options for older PCs and laptops on battery.", NO_GPU,
           {"stt_gpu": False, "stt_model": "base.en", "theme": "minimal", "live_mode": False,
            "auto_look": "ask"}),
    Preset("private", "Private", "Screenshots only when you ask, nothing remembered after closing.", NO_GPU,
           {"auto_look": "ask", "history_mode": "session", "learn_about_me": False}),
    Preset("requests", "Save free requests",
           "Fewer screenshots and less sent per question, so free limits last longer.", NO_GPU,
           {"auto_look": "ask", "smart_tools": True, "history_mode": "session"}),
)
BY_ID = {p.id: p for p in BUILT_IN}


def changes(settings: dict, current: dict) -> list[tuple[str, object, object]]:
    """(setting, now, after) for every setting the preset would change, in KEYS order."""
    return [(k, current.get(k), settings[k]) for k in KEYS if k in settings and current.get(k) != settings[k]]


def needs_restart(changed: list) -> bool:
    return any(k in RESTART_KEYS for k, _, _ in changed)


def suggest(pc=None) -> str | None:
    """The built-in preset that fits this PC best, or None when the hardware isn't known.

    Uses jarvis.core.hardware (the PC check) when it exists; without it there is no suggestion."""
    if pc is None:
        try:
            from . import hardware          # noqa: PLC0415 (optional module)
            pc = hardware.this_pc()
        except Exception:
            return None
    gpu = getattr(pc, "gpu", None)
    ram, threads = getattr(pc, "ram_gb", 0) or 0, getattr(pc, "threads", 0) or 0
    if gpu is not None and (gpu.vram_gb or 0) >= 6:
        return "best"
    if (ram and ram < 8) or (threads and threads <= 4):
        return "light"
    if not ram and gpu is None:
        return None                         # nothing detected (not Windows): don't guess
    return "default"


# ---- the user's own presets

def _path():
    return paths.data_dir() / "presets.json"


def clean_name(name) -> str:
    return safe_line(name, 200)[:NAME_LIMIT].strip()


def load_user() -> dict:
    p = _path()
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        log.exception("presets.json is unreadable; ignoring it (file left untouched)")
        return {}
    out = {}
    for name, settings in (data.items() if isinstance(data, dict) else []):
        n = clean_name(name)
        if n and isinstance(settings, dict):
            out[n] = {k: settings[k] for k in KEYS if k in settings}
    return out


def _write(data: dict) -> None:
    p = _path()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(p)


def save_user(name, settings: dict) -> str | None:
    """Save (or replace) a preset of the user's. Returns a short problem to show, or None when saved."""
    n = clean_name(name)
    if not n:
        return "Type a name for the preset."
    if n.lower() in {p.name.lower() for p in BUILT_IN}:
        return f'"{n}" is a built-in preset. Pick another name.'
    data = load_user()
    if n not in data and len(data) >= MAX_USER:
        return f"You can keep up to {MAX_USER} presets. Delete one first."
    data[n] = {k: settings[k] for k in KEYS if k in settings}
    _write(data)
    return None


def delete_user(name) -> None:
    data = load_user()
    if data.pop(clean_name(name), None) is not None:
        _write(data)
