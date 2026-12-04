"""Self-check (jarvis/core/selfcheck.py, jarvis/core/ui/screens_check.py): checks that run on the real PC."""
import io
import wave

import numpy as np
import pytest

from jarvis.core import config, providers, secrets, selfcheck as sc
from jarvis.core.selfcheck import OK, PROBLEM, SKIP, Env, Result


def cfg(**kw):
    c = dict(config.DEFAULTS)
    c.update(kw)
    return c


# ---------- runner, summary, report ----------
def test_run_reports_each_result_and_turns_a_crash_into_a_problem():
    seen = []

    def good(env):
        return Result("Good", OK, "fine")

    def check_broken_thing(env):
        raise RuntimeError("boom")
    out = sc.run(Env(cfg()), checks=[good, check_broken_thing], on_result=seen.append)
    assert [r.status for r in out] == [OK, PROBLEM] and seen == out
    assert out[1].area == "Broken thing" and "Details are in the log" in out[1].detail


def test_summary_counts():
    rs = [Result("a", OK, ""), Result("b", OK, ""), Result("c", PROBLEM, ""), Result("d", SKIP, "")]
    assert sc.summary(rs) == "2 passed  ·  1 needs a look  ·  1 skipped"
    assert sc.summary(rs[:2]) == "2 passed"


def test_report_hides_keys_and_emails():
    rep = sc.report([Result("AI keys", PROBLEM, "sk-abcdefghijklmnopqrstuvwxyz refused for me@example.com"),
                     Result("Spotify", SKIP, "Not set up")])
    assert "sk-abc" not in rep and "me@example.com" not in rep
    assert "[LOOK] AI keys" in rep and "[skip] Spotify: Not set up" in rep
    from jarvis import __version__
    assert __version__ in rep


def test_every_check_is_read_only_by_name():
    # The self-check must never change settings: no check may call config.save or a set_* secret.
    import inspect
    src = inspect.getsource(sc)
    for bad in ("config.save", "set_api_key", "set_provider_key", "set_token(", "set_refresh_token",
                "send_intercom", "jumpscare", "generate_content", ".generate("):
        assert bad not in src, bad


# ---------- AI keys ----------
def test_ai_keys(monkeypatch):
    monkeypatch.setattr(secrets, "get_api_key", lambda: "AIza" + "x" * 35)
    monkeypatch.setattr(sc, "_gemini_key_ok", lambda c, k: (True, "Google accepted it."))
    keys = {"groq1": "gsk_" + "y" * 30}
    monkeypatch.setattr(secrets, "get_provider_key", lambda pid: keys.get(pid))

    class Adapter:
        def __init__(self, ok):
            self.ok = ok

        def list_models(self, key):
            if not self.ok:
                raise providers.ProviderError(401, "no")
            return ["m1", "m2"]
    monkeypatch.setattr(providers, "make_adapter", lambda e: Adapter(e["id"] == "groq1"))
    gem = dict(providers.GEMINI_ENTRY)
    groq = {"id": "groq1", "kind": "openai", "name": "Groq", "preset": "groq", "enabled": True}
    r = sc.check_ai_keys(Env(cfg(providers=[gem, groq])))
    assert r.status == OK and r.detail == "Google Gemini and Groq keys work"
    keys["oa"] = "sk-" + "z" * 30
    oa = {"id": "oa", "kind": "openai", "name": "OpenAI", "preset": "openai", "enabled": True}
    r = sc.check_ai_keys(Env(cfg(providers=[gem, groq, oa])))
    assert r.status == PROBLEM and "OpenAI (key refused)" in r.detail
    off = dict(oa, enabled=False)
    assert sc.check_ai_keys(Env(cfg(providers=[gem, off]))).status == OK


def test_no_key_at_all(monkeypatch):
    monkeypatch.setattr(secrets, "get_api_key", lambda: None)
    monkeypatch.setattr(secrets, "get_provider_key", lambda pid: None)
    r = sc.check_ai_keys(Env(cfg()))
    assert r.status == PROBLEM and "No AI key" in r.detail


# ---------- hearing and wake word ----------
class FakeWake:
    def __init__(self, peak_at, width=2):
        self.i, self.peak_at, self.width = 0, peak_at, width

    def score(self, frame):
        assert len(frame) == 1280
        self.i += 1
        return 0.93 if self.peak_at <= self.i < self.peak_at + self.width else 0.01

    def reset(self):
        self.i = 0


def test_best_wake_score():
    assert sc.best_wake_score(FakeWake(5), np.zeros(1280 * 10, np.int16)) == pytest.approx(0.93)
    assert sc.best_wake_score(FakeWake(99), np.zeros(1280 * 10, np.int16)) == pytest.approx(0.01)
    # judged like the live wake gate: a one-frame spike doesn't count when 2 frames in a row are needed
    clip = np.zeros(1280 * 10, np.int16)
    assert sc.best_wake_score(FakeWake(5, width=1), clip, frames=2) == pytest.approx(0.01)
    assert sc.best_wake_score(FakeWake(5, width=2), clip, frames=2) == pytest.approx(0.93)


def test_wake_word_check(monkeypatch):
    from jarvis.core.voice import engines
    env = Env(cfg(wake_sensitivity=0.5))
    env.clip = np.zeros(1280 * 10, np.int16)
    monkeypatch.setattr(engines, "WakeWord", lambda name: FakeWake(3))
    r = sc.check_wake_word(env)
    assert r.status == OK and "0.93" in r.detail and "0.50" in r.detail
    env.cfg["wake_sensitivity"] = 0.05                 # strict: needs 0.95
    assert sc.check_wake_word(env).status == PROBLEM


def test_custom_wake_word_is_skipped(monkeypatch):
    from jarvis.core.voice import wakewords
    monkeypatch.setattr(wakewords, "resolve", lambda v: "C:/x/computer.onnx")
    assert sc.check_wake_word(Env(cfg(wake_model="computer.onnx"))).status == SKIP


def test_hearing_uses_the_running_speech_to_text():
    class Stt:
        def __init__(self, text):
            self.text = text

        def transcribe(self, audio):
            return self.text

    class VA:
        stt = Stt(" What time is it?")
    env = Env(cfg(), va=VA())
    env.clip = np.zeros(16000, np.int16)
    r = sc.check_hearing(env)
    assert r.status == OK and 'heard "What time is it?"' in r.detail
    VA.stt = Stt("what's the weather")
    assert sc.check_hearing(env).status == PROBLEM


def test_offline_hearing_is_skipped(monkeypatch):
    def no_internet(text, voice="x"):
        raise OSError("offline")
    monkeypatch.setattr(sc, "_edge_audio", no_internet)
    env = Env(cfg())
    assert sc.check_hearing(env).status == SKIP
    assert sc.check_wake_word(env).status == SKIP


def test_to_16k_decodes_and_pads():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes((np.sin(np.arange(24000) / 10) * 8000).astype(np.int16).tobytes())
    pcm = sc.to_16k(buf.getvalue())
    assert pcm.dtype == np.int16
    assert abs(len(pcm) - 3 * 16000) < 50              # 1 s of sound + 1 s quiet either side
    assert not pcm[:16000].any() and pcm[20000:30000].any()


# ---------- sign-ins and other checks skip when not set up ----------
def test_not_set_up_is_skipped(monkeypatch):
    from jarvis.pc import clickup, obs_clip, spotify
    monkeypatch.setattr(clickup, "get_token", lambda: None)
    monkeypatch.setattr(spotify, "get_refresh_token", lambda: None)
    monkeypatch.setattr(obs_clip, "get_password", lambda: None)
    env = Env(cfg())
    for check in (sc.check_calendar, sc.check_clickup, sc.check_spotify, sc.check_obs, sc.check_weather,
                  sc.check_linked_pcs, sc.check_graphics_card):
        assert check(env).status == SKIP, check.__name__


def test_clickup_refused(monkeypatch):
    from jarvis.pc import clickup
    monkeypatch.setattr(clickup, "get_token", lambda: "pk_1_ABC")

    class Client:
        def __init__(self, token):
            pass

        def user(self):
            raise clickup.ClickUpError("ClickUp refused the token.")
    monkeypatch.setattr(clickup, "Client", Client)
    r = sc.check_clickup(Env(cfg(clickup_enabled=True)))
    assert r.status == PROBLEM and "Connect again" in r.fix and "Connect" in sc.report([r])


def test_linked_pcs():
    class Link:
        running = True

        def __init__(self, states):
            self.states = states

        def peer_states(self):
            return self.states
    env = Env(cfg(link_enabled=True), link=Link([{"name": "laptop", "state": "on"}]))
    r = sc.check_linked_pcs(env)
    assert r.status == OK and r.detail == "laptop is on and paired"
    env.link = Link([{"name": "laptop", "state": "on"}, {"name": "den", "state": "off"}])
    r = sc.check_linked_pcs(env)
    assert r.status == PROBLEM and "den (off)" in r.detail
    env.link = None
    assert sc.check_linked_pcs(env).status == SKIP      # selfcheck.bat: the link belongs to the running Jarvis


def test_saved_files_on_a_fresh_install():
    r = sc.check_saved_files(Env(cfg()))
    assert r.status == OK and r.detail == "0 notes, 0 routines, 0 saved scares load fine"


# ---------- screens ----------
def test_popup_sheet_draws_every_look_smoothly(tmp_path):
    from jarvis.core.ui import looks, screens_check
    path, problems = screens_check.popup_sheet(tmp_path)
    assert path.exists() and not problems
    from PIL import Image
    img = Image.open(path)
    assert img.width > 5 * 300 and img.height > len(looks.LOOKS) * 60


def test_is_smooth():
    from PIL import Image, ImageDraw
    from jarvis.core.ui import screens_check
    hard = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    ImageDraw.Draw(hard).rectangle([5, 5, 30, 30], fill=(255, 0, 0, 255))
    assert not screens_check.is_smooth(hard)
    soft = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    for a in range(1, 40):
        soft.putpixel((a, 0), (255, 0, 0, a * 6))
    assert screens_check.is_smooth(soft)


def test_screens_result_text():
    from jarvis.core.ui import screens_check
    r = screens_check.result_from(96, 8, 7, [], [])
    assert r.status == OK and r.detail.startswith("12 Settings pages in 8 themes and 7 pop-up looks drawn")
    r = screens_check.result_from(96, 8, 7, ['Tactical > AI: "Keys are k..."'] * 2, [])
    assert r.status == PROBLEM and "1 cut-off text, e.g. AI: \"Keys are k...\" (in 1 theme)" in r.detail and "See pictures" in r.fix


def test_old_pictures_are_cleared(jarvis_home):
    from jarvis.core.ui import screens_check
    f = jarvis_home / "selfcheck"
    f.mkdir()
    (f / "old.png").write_bytes(b"x")
    assert screens_check.folder() == f and not (f / "old.png").exists()


def _tk_root():
    try:
        import customtkinter as ctk
        root = ctk.CTk()
        root.withdraw()
        return ctk, root
    except Exception as e:  # no display / Tk problem
        pytest.skip(f"Tk unavailable: {e}")


def test_cut_off_text_is_found():
    from jarvis.core.ui import screens_check
    ctk, root = _tk_root()
    try:
        import tkinter as tk
        page = tk.Frame(root)
        page.pack()
        box = tk.Frame(page, width=60, height=30)
        box.pack()
        box.pack_propagate(False)
        tk.Label(box, text="A much too long caption for this box").pack(side="left")
        tk.Label(page, text="fits").pack()
        root.deiconify()
        root.update()
        found = screens_check.find_cut_off("General", page)
        assert found == ['General: "A much too long caption for this box"']
    finally:
        root.destroy()


def test_settings_pictures_in_one_theme(monkeypatch, tmp_path):
    """The real Settings window, every page, scrolled and stitched (the screen grab is faked)."""
    from PIL import Image
    from jarvis.core.ui import screens_check, settings_themes, settings_window
    monkeypatch.setattr(secrets, "get_api_key", lambda: None)
    monkeypatch.setattr(settings_themes, "LABELS", {"standard": "Jarvis (standard)"})
    grabs = []

    def grab(x, y, w, h):
        grabs.append((w, h))
        return Image.new("RGB", (max(1, w), max(1, h)), (40, 40, 40))
    ctk, root = _tk_root()
    try:
        shooter = screens_check.SettingsShooter(root, cfg(), tmp_path, grab=grab)
        for _wait in shooter.steps():
            root.update()
        assert shooter.pages_done == len(settings_window.PAGES)
        assert (tmp_path / "settings_01_standard.png").exists() and len(grabs) > len(settings_window.PAGES)
    except Exception as e:
        if "TclError" in type(e).__name__:
            pytest.skip(f"Tk problem on this machine: {e}")
        raise
    finally:
        root.destroy()


def test_tests_window_has_the_self_check(monkeypatch):
    from jarvis.core.ui import manual_tests as mt
    ctk, root = _tk_root()
    try:
        top = mt.open_window(ctk, root)
        panel = top.self_check
        assert panel.run_btn.cget("text") == "Run self-check"
        panel.results = [Result("Spotify", OK, "Connected"), Result("Mic", PROBLEM, "USB Mic missing",
                                                                     short="Mic not found", fix="Plug it in."),
                         Result("Calendar", SKIP, "Not set up")]
        panel.show_results()
        texts = []

        def walk(w):
            for c in w.winfo_children():
                try:
                    texts.append(c.cget("text"))
                except Exception:
                    pass
                walk(c)
        walk(panel.banner)
        walk(panel.box)
        assert "1 thing needs a look" in texts and "Mic not found" in texts and "Fix: Plug it in." in texts
        assert "Working" in texts and "Calendar" in texts
        assert "USB Mic missing" in texts           # the details are there, just folded away
        panel.copy()
        assert "[PASS] Spotify: Connected" in top.clipboard_get()
        top.destroy()
    finally:
        root.destroy()


def test_voices_wording(monkeypatch):
    """Self-check said "... and Jamaican (Gemini) has its key can speak". Each part now reads on its own."""
    from jarvis.core.voice import jamaican
    monkeypatch.setattr(sc, "test_clip", lambda env: b"")
    monkeypatch.setattr(jamaican, "is_downloaded", lambda: True)
    monkeypatch.setattr(jamaican, "JamaicanVoice", lambda: type("V", (), {
        "ready": lambda self: True, "synth": lambda self, t, sr: [0.0]})())
    monkeypatch.setattr(sc.secrets, "get_api_key", lambda: "AIzaFAKE")
    r = sc.check_voices(Env(cfg(tts_voice="jamaican-gemini")))
    assert r.status == OK
    assert r.detail == "British (online) and Jamaican (local) can speak; Jamaican (Gemini) has its key"
