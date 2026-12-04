"""Volume (pycaw) and media keys."""
import ctypes
import logging
from ctypes import wintypes

from jarvis.core import config
from jarvis.core.registry import Tool
from jarvis.core.voice import volume as voice_volume

log = logging.getLogger(__name__)

VK = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2}
KEYEVENTF_KEYUP = 0x0002
INPUT_KEYBOARD = 1


def _endpoint():
    import comtypes
    from pycaw.pycaw import AudioUtilities
    try:
        comtypes.CoInitialize()
    except OSError:
        pass                                   # already initialised in this thread
    return AudioUtilities.GetSpeakers().EndpointVolume


def _state(ep) -> dict:
    return {"volume": round(ep.GetMasterVolumeLevelScalar() * 100), "muted": bool(ep.GetMute())}


def get_volume() -> dict:
    return _state(_endpoint())


def set_volume(percent) -> dict:
    p = max(0, min(100, int(round(float(percent)))))
    ep = _endpoint()
    ep.SetMasterVolumeLevelScalar(p / 100, None)
    if p > 0 and ep.GetMute():
        ep.SetMute(0, None)
    return _state(ep)


def change_volume(delta) -> dict:
    ep = _endpoint()
    cur = round(ep.GetMasterVolumeLevelScalar() * 100)
    return set_volume(cur + float(delta))


def set_mute(muted) -> dict:
    ep = _endpoint()
    ep.SetMute(1 if muted else 0, None)
    return _state(ep)


JARVIS_STEP = 15          # "speak louder" with no number: about one notch on the settings slider


def get_jarvis_volume(cfg: dict) -> dict:
    return {"jarvis_voice_volume": voice_volume.clamp(cfg.get("voice_volume", voice_volume.DEFAULT))}


def set_jarvis_volume(cfg: dict, percent) -> dict:
    """Jarvis's own voice (cfg is the shared live dict: the speaker hears it at once). Saved for next time."""
    cfg["voice_volume"] = voice_volume.clamp(percent)
    config.save(cfg)
    return get_jarvis_volume(cfg)


def change_jarvis_volume(cfg: dict, delta=JARVIS_STEP) -> dict:
    cur = get_jarvis_volume(cfg)["jarvis_voice_volume"]
    try:
        d = float(delta)
    except (TypeError, ValueError):
        d = JARVIS_STEP
    return set_jarvis_volume(cfg, cur + d)


class _KBD(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _MOUSE(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _KBD), ("mi", _MOUSE)]
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


def send_key(vk: int) -> None:
    """Press and release one virtual key via SendInput."""
    items = (_INPUT * 2)()
    for i, flags in enumerate((0, KEYEVENTF_KEYUP)):
        items[i].type = INPUT_KEYBOARD
        items[i].ki = _KBD(vk, 0, flags, 0, 0)
    ctypes.windll.user32.SendInput(2, ctypes.byref(items), ctypes.sizeof(_INPUT))


def media_control(action: str) -> dict:
    vk = VK.get(str(action).lower().replace(" ", "_"))
    if vk is None:
        return {"error": f"Unknown action {action}. Use play_pause, next, previous or stop."}
    send_key(vk)
    return {"done": action}


# Words that point to these tools; a request only describes the tools whose topic matches.
TOPICS = [
    ("volume", r"volume|louder|quieter|softer|mute|muted|unmute|sound|loud|quiet|turn\s+(it|that|this|the\s+\w+)?"
               r"\s*(up|down)|crank|lower|raise", ["get_volume", "set_volume", "change_volume", "set_mute"]),
    ("jarvis_volume", r"volume|louder|quieter|softer|loud|quiet|speak\s+up|your\s+voice|voice",
     ["get_jarvis_volume", "set_jarvis_volume", "change_jarvis_volume"]),
    ("music", r"play|playing|pause|resume|stop|skip|next|previous|back|song|songs|track|music|tune|tunes",
     ["media_control"]),
]


def register(reg, cfg: dict) -> None:
    def obj(props, req=()):
        return {"type": "object", "properties": props, "required": list(req)}

    def T(**kw):
        reg.register(Tool(module="pc", visual=False, **kw))

    T(name="get_volume", side_effect=False, description="Get the current system volume (0-100) and whether it is muted.",
      handler=get_volume)
    T(name="set_volume", description="Set the PC (system) volume to a percentage from 0 to 100. If the user means the "
                                    "music or Spotify, use spotify_volume instead when it is available. If they mean "
                                    "Jarvis's own voice (\"speak up\", \"your voice\", \"talk quieter\"), use "
                                    "set_jarvis_volume.",
      handler=lambda percent: set_volume(percent),
      parameters=obj({"percent": {"type": "number"}}, ["percent"]))
    T(name="change_volume", description="Raise or lower the PC (system) volume by a number of percentage points "
                                       "(e.g. 10 or -10). If the user means the music or Spotify, use "
                                       "spotify_volume instead when it is available. For Jarvis's own voice use "
                                       "change_jarvis_volume.",
      handler=lambda delta: change_volume(delta),
      parameters=obj({"delta": {"type": "number"}}, ["delta"]))
    T(name="set_mute", description="Mute (true) or unmute (false) the system sound.",
      handler=lambda muted: set_mute(muted),
      parameters=obj({"muted": {"type": "boolean"}}, ["muted"]))
    # Jarvis's own voice volume (settings: Voice > "Jarvis's voice volume"); never the PC volume.
    T(name="get_jarvis_volume", side_effect=False,
      description="Get the volume of Jarvis's own voice (0-100), not the PC volume.",
      handler=lambda: get_jarvis_volume(cfg))
    T(name="set_jarvis_volume",
      description="Set the volume of Jarvis's own voice to a percentage (0-100), not the PC volume. Use it when "
                  "the user talks about your voice or how loud you speak (\"speak up\", \"your voice to 50\", "
                  "\"Jarvis volume 30%\"). A bare \"volume 50\" or \"turn it up\" means the PC volume.",
      handler=lambda percent: set_jarvis_volume(cfg, percent),
      parameters=obj({"percent": {"type": "number"}}, ["percent"]))
    T(name="change_jarvis_volume",
      description="Make Jarvis's own voice louder (positive) or quieter (negative) by percentage points, not the "
                  f"PC volume. Use {JARVIS_STEP} or -{JARVIS_STEP} when no amount is given (\"speak louder\", "
                  "\"talk quieter\", \"you're too loud\").",
      handler=lambda delta=JARVIS_STEP: change_jarvis_volume(cfg, delta),
      parameters=obj({"delta": {"type": "number"}}))
    T(name="media_control", description="Control media playback: play_pause, next, previous or stop.",
      handler=lambda action: media_control(action),
      parameters=obj({"action": {"type": "string", "enum": list(VK)}}, ["action"]))
