"""Self-check: Jarvis checks itself on the real PC, so the manual test list (MANUAL_TESTS.md) stays short.

Runs from the "Run self-check" button in the Tests window (jarvis/core/ui/manual_tests.py) or from
selfcheck.bat (`python -m jarvis --self-check`). Every check is read-only:
- it changes no settings and sends nothing to other people or PCs,
- it uses no AI requests (keys are tested by listing models, like Settings' "Test key"),
- nothing it hears or draws leaves the PC, apart from the online British voice (edge-tts) that
  speaks the test sentence "Hey Jarvis. What time is it?", the same service Jarvis talks through.

Each check returns Result(area, status, detail). status: OK, PROBLEM ("needs a look") or SKIP (not set up).
A check that crashes becomes a PROBLEM with a short message; the details go to the log.
The "Screens" check (pictures of every Settings page and pop-up look) needs the Tk main thread, so it
lives in jarvis/core/ui/screens_check.py and the window or the command line adds it.
"""
import asyncio
import logging
import time
from dataclasses import dataclass

import numpy as np

from . import config, feedback, providers, secrets

log = logging.getLogger(__name__)

OK, PROBLEM, SKIP = "ok", "problem", "skip"
TEST_SENTENCE = "Hey Jarvis. What time is it?"
HEARD_WORDS = ("what", "time")            # speech-to-text must hear both
RATE = 16000                              # what the wake word and speech-to-text listen at


@dataclass
class Result:
    area: str
    status: str
    detail: str                           # the full story (shown in the drop-down and in the report)
    short: str = ""                       # a few words for the row ("Working", "Sign-in stopped working")
    fix: str = ""                         # what the user should do, for a problem

    @property
    def headline(self) -> str:
        return self.short or {OK: "Working", SKIP: "Not set up"}.get(self.status, self.detail)


class Env:
    """What the checks may use. `va` is the running VoiceAssistant (Tests window) or None (selfcheck.bat):
    with it, the checks reuse its loaded speech-to-text and look at its open mic instead of opening another."""

    def __init__(self, cfg, va=None, link=None):
        self.cfg = cfg
        self.va = va
        self.link = link                  # the running Jarvis Link, or None (then linked PCs are skipped)
        self.clip = None                  # the test sentence at 16 kHz, made once by the hearing check


# ---------- AI keys ----------
def _gemini_key_ok(cfg, key) -> tuple[bool, str]:
    from .ui.app import test_key            # same check as Settings' "Test key": no generation quota
    return test_key(cfg, key)


def check_ai_keys(env) -> Result:
    good, bad = [], []
    for e in env.cfg.get("providers") or [dict(providers.GEMINI_ENTRY)]:
        if not e.get("enabled", True):
            continue
        name = e.get("name") or e.get("id", "?")
        if e.get("kind") == "gemini":
            key = secrets.get_api_key()
            if not key:
                continue
            ok, msg = _gemini_key_ok(env.cfg, key)
            (good if ok else bad).append(name if ok else f"{name} ({msg.rstrip('.')})")
            continue
        no_key = providers.PRESETS.get(e.get("preset"), {}).get("no_key")
        key = secrets.get_provider_key(e.get("id", "")) or ""
        if not key and not no_key:
            continue
        try:
            n = len(providers.make_adapter(e).list_models(key))
            good.append(name) if n else bad.append(f"{name} (no models listed)")
        except providers.ProviderError as ex:
            bad.append(f"{name} (" + ("key refused" if ex.code in (401, 403) else f"error {ex.code}") + ")")
        except Exception as ex:
            log.info("self-check: %s unreachable: %s", name, ex)
            bad.append(f"{name} (can't reach it)")
    if bad:
        return Result("AI keys", PROBLEM, "Not working: " + ", ".join(bad) + ".", short="A key isn't working",
                      fix="Settings > AI: paste the key again and click Test key.")
    if not good:
        return Result("AI keys", PROBLEM, "No AI key is saved.", short="No AI key",
                      fix="Settings > AI: paste a key and click Test key.")
    return Result("AI keys", OK, _and(good) + (" key works" if len(good) == 1 else " keys work"))


# ---------- hearing: the test sentence through the wake word and speech-to-text ----------
def _edge_audio(text: str, voice: str = "en-GB-RyanNeural") -> bytes:
    import edge_tts

    async def go():
        out = bytearray()
        async for ch in edge_tts.Communicate(text, voice, connect_timeout=6, receive_timeout=15).stream():
            if ch["type"] == "audio":
                out += ch["data"]
        return bytes(out)
    data = asyncio.run(go())
    if not data:
        raise RuntimeError("no audio returned")
    return data


def to_16k(data: bytes) -> np.ndarray:
    """Encoded audio (mp3/wav) -> 16 kHz mono int16, with a second of quiet before and after (like a mic)."""
    import miniaudio
    d = miniaudio.decode(data, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=RATE)
    pcm = np.frombuffer(d.samples, dtype=np.int16)
    pad = np.zeros(RATE, np.int16)
    return np.concatenate([pad, pcm, pad])


def test_clip(env) -> np.ndarray:
    if env.clip is None:
        env.clip = to_16k(_edge_audio(TEST_SENTENCE))
    return env.clip


def best_wake_score(wake, clip: np.ndarray, frame: int = 1280, frames: int = 1) -> float:
    """Best score held for `frames` frames in a row, as Jarvis's wake gate judges it."""
    from .voice import wakegate
    wake.reset()
    scores = [wake.score(clip[i:i + frame]) for i in range(0, len(clip) - frame + 1, frame)]
    wake.reset()
    return wakegate.sustained(scores, frames)


def check_wake_word(env) -> Result:
    from .voice import wakewords
    from .voice.engines import WakeWord
    chosen = env.cfg.get("wake_model") or wakewords.DEFAULT
    if wakewords.resolve(chosen) != wakewords.DEFAULT:
        return Result("Wake word", SKIP, f'Your own wake word "{wakewords.nice_name(chosen)}" is picked; '
                                         "only \"Hey Jarvis\" can be checked by itself")
    try:
        clip = test_clip(env)
    except Exception as e:
        log.info("self-check: no test sentence: %s", e)
        return Result("Wake word", SKIP, "Needs the internet to make the test sentence")
    from .voice import wakegate
    sens = env.cfg.get("wake_sensitivity", 0.5)
    need = wakegate.threshold(sens)
    score = best_wake_score(WakeWord(wakewords.DEFAULT), clip,   # its own copy: the live one is listening
                            frames=wakegate.patience(sens))
    if score >= need:
        return Result("Wake word", OK, f'"Hey Jarvis" scored {score:.2f} (it wakes at {need:.2f})')
    return Result("Wake word", PROBLEM, f'A computer voice saying "Hey Jarvis" scored only {score:.2f} '
                                        f"(it wakes at {need:.2f}). Real voices often score higher.",
                  short="Score was low", fix='Settings > Voice: click "Test wake word" and say it yourself.')


def check_hearing(env) -> Result:
    try:
        clip = test_clip(env)
    except Exception as e:
        log.info("self-check: no test sentence: %s", e)
        return Result("Hearing", SKIP, "Needs the internet to make the test sentence")
    stt = getattr(env.va, "stt", None)
    stt = getattr(stt, "cpu", stt)          # the GPU engine wraps a CPU one; the CPU one is always loaded
    if stt is None:
        from .voice.engines import Transcriber
        stt = Transcriber(env.cfg.get("stt_model", "base.en"))
    heard = (stt.transcribe(clip) or "").strip()
    if all(w in heard.lower() for w in HEARD_WORDS):
        return Result("Hearing", OK, f'Jarvis said "{TEST_SENTENCE}" to itself and heard "{heard}"')
    return Result("Hearing", PROBLEM, f'Jarvis said "{TEST_SENTENCE}" to itself but heard "{heard or "nothing"}".',
                  short="Didn't hear it right", fix="Send your results to the owner.")


# ---------- voices ----------
def check_voices(env) -> Result:
    from .voice import gemini_tts, jamaican
    parts, problems, notes = [], [], []
    try:
        test_clip(env)                      # the British voice made the test sentence
        parts.append("British (online)")
    except Exception as e:
        log.info("self-check: online voice failed: %s", e)
        problems.append("the online British voice didn't answer (no internet? Jarvis uses Windows' voice then)")
    voice = env.cfg.get("tts_voice")
    if voice in (jamaican.VOICE_ID, gemini_tts.VOICE_ID) or jamaican.is_downloaded():
        if not jamaican.is_downloaded():
            problems.append("the Jamaican voice hasn't downloaded yet (it downloads on first use, about 115 MB)")
        else:
            jv = jamaican.JamaicanVoice()
            if jv.ready() and len(jv.synth("Wah gwaan.", 24000)):
                parts.append("Jamaican (local)")
            else:
                problems.append("the Jamaican voice is downloaded but won't speak")
    if voice == gemini_tts.VOICE_ID:
        if secrets.get_api_key():
            notes.append("Jamaican (Gemini) has its key")
        else:
            problems.append("the Gemini Jamaican voice needs a Gemini key")
    if problems:
        return Result("Voices", PROBLEM, _cap("; ".join(problems)) + ".", short="A voice can't speak",
                      fix="Check the internet, then run the self-check again.")
    said = [_and(parts) + " can speak"] if parts else []
    return Result("Voices", OK, _cap("; ".join(said + notes)))


# ---------- sound devices ----------
def check_mic(env) -> Result:
    from .voice import devices
    va = env.va
    mic = getattr(va, "mic", None)
    if mic is not None and getattr(mic, "stream", None) is not None:
        age = time.monotonic() - getattr(mic, "last_frame", 0.0)
        if age < 3:
            return Result("Microphone", OK, f'"{mic.name}" is open and sending sound')
        return Result("Microphone", PROBLEM, f'"{mic.name}" is open but has sent nothing for {age:.0f} s.',
                      short="Mic is silent", fix="Unplug the mic and plug it back in.")
    wanted = env.cfg.get("mic_device", "")
    idx = devices.resolve("input", wanted, env.cfg.get("allowed_virtual_mics", ()))
    if idx is None:
        if not wanted:
            return Result("Microphone", PROBLEM, "Windows has no microphone.", short="No mic found",
                          fix="Plug a mic in, then run the self-check again.")
        return Result("Microphone", PROBLEM, f'"{wanted}" isn\'t plugged in.', short="Mic not plugged in",
                      fix="Plug it in, or pick another mic in Settings > Voice.")
    import sounddevice as sd
    devices.com_init()
    got = []
    with sd.InputStream(device=idx, samplerate=RATE, channels=1, dtype="int16", blocksize=1280,
                        callback=lambda d, *_: got.append(len(d)), extra_settings=devices.wasapi_settings()):
        time.sleep(1.0)
    name = sd.query_devices(idx)["name"]
    if got:
        return Result("Microphone", OK, f'"{name}" opens and sends sound')
    return Result("Microphone", PROBLEM, f'"{name}" opened but sent no sound.', short="Mic is silent",
                  fix="Unplug the mic and plug it back in.")


def check_speaker(env) -> Result:
    from .voice import devices
    wanted = env.cfg.get("speaker_device", "")
    if devices.resolve("output", wanted) is None:
        if not wanted:
            return Result("Speaker", PROBLEM, "Windows has no speaker or headphones.", short="No speaker found",
                          fix="Plug in speakers or headphones.")
        return Result("Speaker", PROBLEM, f'"{wanted}" isn\'t plugged in, so Jarvis uses the Windows default.',
                      short="Speaker not plugged in", fix="Plug it in, or pick another in Settings > Voice.")
    return Result("Speaker", OK, f'"{wanted or "Windows default"}" is there')


# ---------- sign-ins ----------
def check_calendar(env) -> Result:
    from jarvis.pc import google_calendar as gc
    if not env.cfg.get("calendar_enabled") or not gc.is_connected():
        return Result("Calendar", SKIP, "Not set up")
    get_events, _add, _brief = gc.make_tools(env.cfg)
    out = get_events(1)                      # read only; titles stay on the PC (only "it worked" is shown)
    if out.get("error"):
        return Result("Calendar", PROBLEM, out["error"], short="Can't read the calendar",
                      fix="Settings > Integrations > Google Calendar: connect it again.")
    return Result("Calendar", OK, "Connected, today's events can be read")


def check_clickup(env) -> Result:
    from jarvis.pc import clickup
    token = clickup.get_token()
    if not env.cfg.get("clickup_enabled") or not token:
        return Result("ClickUp", SKIP, "Not set up")
    try:
        clickup.Client(token).user()
    except clickup.ClickUpError as e:
        return Result("ClickUp", PROBLEM, str(e), short="Sign-in stopped working",
                      fix="Settings > Integrations > ClickUp: click Connect again.")
    return Result("ClickUp", OK, "Connected")


def check_spotify(env) -> Result:
    from jarvis.pc import spotify
    if not spotify.get_refresh_token():
        return Result("Spotify", SKIP, "Not set up")
    try:
        spotify.Client(spotify.client_id(env.cfg)).req("GET", "/me")
    except spotify.SpotifyError as e:
        return Result("Spotify", PROBLEM, str(e), short="Spotify said no",
                      fix="Settings > Integrations > Spotify: connect it again.")
    return Result("Spotify", OK, "Connected")


def check_obs(env) -> Result:
    from jarvis.pc import obs_clip
    pw = obs_clip.get_password()
    if not pw:
        return Result("OBS", SKIP, "Not set up")
    try:
        with obs_clip.ObsClient(int(env.cfg.get("obs_port", 4455)), pw) as obs:
            obs.request("GetVersion")
    except Exception as e:
        log.info("self-check: OBS: %s", e)
        return Result("OBS", PROBLEM, "Couldn't reach OBS's WebSocket server.", short="OBS isn't answering",
                      fix="Open OBS (Tools > WebSocket Server Settings: on), then run again.")
    return Result("OBS", OK, "OBS answers, so \"clip that\" can work")


def check_weather(env) -> Result:
    from jarvis.pc import weather
    city = (env.cfg.get("home_city") or "").strip()
    if not city:
        return Result("Weather", SKIP, "No home city set (Settings > PC & games)")
    out = weather.make_get_weather(env.cfg)("", 1)
    if out.get("error"):
        return Result("Weather", PROBLEM, out["error"], short="Can't get the weather",
                      fix="Check the home city in Settings > PC & games.")
    return Result("Weather", OK, f"Today's weather for {city} can be read")


def check_linked_pcs(env) -> Result:
    if not env.cfg.get("link_enabled"):
        return Result("Linked PCs", SKIP, "Not switched on")
    if env.link is None or not getattr(env.link, "running", False):
        return Result("Linked PCs", SKIP, "Checked only from the Tests window while Jarvis runs")
    states = env.link.peer_states()
    if not states:
        return Result("Linked PCs", SKIP, "No PCs paired yet")
    on = [s["name"] for s in states if s["state"] == "on"]
    off = [f'{s["name"]} ({s["state"]})' for s in states if s["state"] != "on"]
    if off:
        return Result("Linked PCs", PROBLEM, (f"{_and(on)} on; " if on else "") + "not reachable: " + ", ".join(off),
                      short="A PC isn't answering", fix="Make sure Jarvis is running on the other PC.")
    return Result("Linked PCs", OK, f"{_and(on)} {'is' if len(on) == 1 else 'are'} on and paired")


# ---------- saved things ----------
def check_saved_files(env) -> Result:
    """Notes, routines and saved scares load, and every saved scare still has its picture."""
    from jarvis.pc import notes, routines, scare_library
    n = len(notes.load_notes())
    r = len(routines.load_routines())
    lib = scare_library.library()
    lib.load()
    missing = []
    for s in lib.all():
        try:
            pic, _snd = lib.files(s.id)
            if not pic:
                missing.append(s.name)
        except Exception:
            missing.append(s.name)
    counts = f"{n} note{'s' * (n != 1)}, {r} routine{'s' * (r != 1)}, {len(lib.all())} saved scare" \
             f"{'s' * (len(lib.all()) != 1)}"
    if missing:
        return Result("Saved things", PROBLEM, f"{counts}; these scares lost their picture: {', '.join(missing)}.",
                      short="A scare lost its picture", fix="Settings > Linked PCs: delete it and add it again.")
    return Result("Saved things", OK, f"{counts} load fine")


def check_start_with_windows(env) -> Result:
    import sys
    if sys.platform != "win32":
        return Result("Start with Windows", SKIP, "Windows only")
    from . import autostart
    want, have = bool(env.cfg.get("start_with_windows")), autostart.is_enabled()
    if want == have:
        return Result("Start with Windows", OK, "On, and Windows will start it" if want else "Off, as set")
    return Result("Start with Windows", PROBLEM, "The setting says " + ("on" if want else "off") +
                  " but Windows has it " + ("on" if have else "off") + ".", short="Out of step with Windows",
                  fix="Settings > General: click Save.")


def check_graphics_card(env) -> Result:
    if not env.cfg.get("stt_gpu"):
        return Result("Graphics card speech", SKIP, "Off (Settings > Voice)")
    from .voice import gpu_stt
    if not gpu_stt.is_installed():
        return Result("Graphics card speech", PROBLEM, "Switched on but not installed yet; it installs in the "
                                                       "background after Save (a few minutes).",
                      short="Still installing", fix="Wait a few minutes, then run the self-check again.")
    return Result("Graphics card speech", OK, "Installed (needs a DirectX 12 graphics card: AMD, Intel or NVIDIA)")


def check_local_brain(env) -> Result:
    """Asks the local backup brain one short question and saves how fast it was (Settings > AI shows it)."""
    from . import hardware, local_brain
    if not local_brain.is_set_up(env.cfg):
        return Result("Local backup brain", SKIP, "Not set up (Settings > AI)")
    fix = "Settings > AI: click \"Set up again\"."
    try:
        local_brain.start()
    except Exception as e:
        return Result("Local backup brain", PROBLEM, f"Ollama isn't running: {e}", short="Ollama isn't running",
                      fix=fix)
    if not local_brain.has_model(local_brain.MODEL_NAME):
        return Result("Local backup brain", PROBLEM, "Ollama runs, but the brain's model is missing.",
                      short="Model missing", fix=fix)
    try:
        m = local_brain.benchmark()
        local_brain.unload()
    except Exception as e:
        log.warning("self-check: local brain didn't answer", exc_info=True)
        return Result("Local backup brain", PROBLEM, f"It didn't answer: {str(e)[:150]}", short="Didn't answer",
                      fix=fix)
    plan = hardware.plan_brain(hardware.this_pc())
    hardware.save_measured("brain", {"model": plan.model, **m})
    secs = hardware.answer_seconds(m["prompt_tps"], m["reply_tps"])
    where = "graphics card" if m.get("on_gpu") else "processor" if m.get("on_gpu") is False else "this PC"
    return Result("Local backup brain", OK, f"Answered on the {where}: about {secs:.1f} s per answer, "
                                            f"{m['load_s']:.0f} s to load")


CHECKS = [check_ai_keys, check_hearing, check_wake_word, check_voices, check_mic, check_speaker,
          check_calendar, check_clickup, check_spotify, check_obs, check_weather, check_linked_pcs,
          check_saved_files, check_start_with_windows, check_graphics_card, check_local_brain]


def run(env, checks=None, on_result=None) -> list[Result]:
    """Run every check in turn (in this thread). on_result(result) is called as each one finishes."""
    out = []
    for fn in checks or CHECKS:
        area = fn.__name__.replace("check_", "").replace("_", " ").capitalize()
        t = time.monotonic()
        try:
            res = fn(env)
        except Exception as e:
            log.exception("self-check %s failed", fn.__name__)
            res = Result(area, PROBLEM, f"The check itself failed ({type(e).__name__}). Details are in the log.",
                         short="The check crashed", fix="Send your results to the owner.")
        log.info("self-check %s: %s in %.1fs", res.area, res.status, time.monotonic() - t)
        out.append(res)
        if on_result:
            on_result(res)
    return out


def summary(results) -> str:
    counts = {s: sum(1 for r in results if r.status == s) for s in (OK, PROBLEM, SKIP)}
    bits = [f"{counts[OK]} passed"]
    if counts[PROBLEM]:
        bits.append(f"{counts[PROBLEM]} need{'s' * (counts[PROBLEM] == 1)} a look")
    if counts[SKIP]:
        bits.append(f"{counts[SKIP]} skipped")
    return "  ·  ".join(bits)


MARK = {OK: "PASS", PROBLEM: "LOOK", SKIP: "skip"}


def report(results) -> str:
    """Plain text to paste to the owner: version line, one line per check. Keys, emails and the
    Windows user name are blanked out (same cleaning as Send feedback)."""
    lines = ["Jarvis self-check", feedback.system_info(), summary(results), ""]
    lines += [f"[{MARK.get(r.status, r.status)}] {r.area}: {r.detail}" + (f" Fix: {r.fix}" if r.fix else "")
              for r in results]
    return feedback.clean("\n".join(lines))


def _and(items) -> str:
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def main(argv=None) -> int:
    """selfcheck.bat: run every check (and the Screens pictures) and print the results."""
    from . import logs
    logs.setup(get_key=secrets.get_api_key, file="selfcheck.log")
    cfg = config.load()
    print("Jarvis self-check. This takes about 2 minutes; windows flash while it draws the screens.\n")
    env = Env(cfg)

    def show(r):
        print(f"  [{MARK[r.status]}] {r.area}: {r.detail}", flush=True)
    results = run(env, on_result=show)
    try:
        from .ui import screens_check
        res = screens_check.run_standalone(cfg)
        show(res)
        results.append(res)
    except Exception:
        log.exception("self-check screens failed")
        res = Result("Screens", PROBLEM, "Couldn't draw the screens. Details are in the log.")
        show(res)
        results.append(res)
    print("\n" + summary(results))
    print("To send these to the owner, copy the lines above (no keys or passwords are in them).")
    print("Details are in %APPDATA%\\Jarvis\\logs\\selfcheck.log.")
    return 0 if not any(r.status == PROBLEM for r in results) else 1
