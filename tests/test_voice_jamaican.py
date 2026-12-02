"""Jamaican voice: text front end, model input, speaker fallback. No model download in tests."""
import numpy as np
import pytest

from jarvis.core import greeting, personality
from jarvis.core.voice import jamaican as jm
from jarvis.core.voice import speaker as sp


def test_to_mms_text_keeps_only_model_alphabet():
    t = jm.to_mms_text("Wa gwaan, bas! The timer's set for 10 minutes (50%).")
    assert set(t) <= set(jm.CHAR_IDS)
    assert t == "wa gwaan bas di taim-a set fi ten minits fifti pasent"


def test_spellings_tuned_by_ear():
    assert jm.to_mms_text("Your pizza is ready now") == "yu pizza a reddi nau"
    assert jm.to_mms_text("mi kyaan fain dat aap pan yu kompyuuta") == \
        "mi kyaan fain dat ap-li-kie-shan pan yu kompyuuta"
    assert jm.to_mms_text("Volume set to 40, update ready") == "volyum set tu fuorti ap-deit reddi"


def test_tuple_spellings_take_turns():
    jm._TURNS.clear()
    said = [jm.to_mms_text("remember") for _ in range(4)]
    assert said == ["memba", "rimemba", "ri-mem-ba", "memba"]
    assert set(jm.to_mms_text("screenshot") + " " + jm.to_mms_text("screenshot")) <= set(jm.CHAR_IDS)


def test_numbers_and_letters_the_model_lacks():
    assert jm.to_mms_text("21") == "twenti wan"
    assert jm.to_mms_text("105") == "wan onjred an faiv"
    assert jm.to_mms_text("2500") == "tuu tousan faiv onjred"
    assert jm.to_mms_text("22.5") == "twenti tuu point faiv"
    assert jm.to_mms_text("quiz box") == "kuiz boks"
    assert jm.to_mms_text("```**") == ""


def test_owner_picked_spellings_pass_through():
    line = "jos aks mi enitaim an mi wi du it kwik kwik"
    assert jm.to_mms_text(line) == line


def test_encode_puts_blanks_around_every_char():
    assert jm.encode("ab") == [0, 2, 0, 18, 0]
    assert jm.encode("a?") == [0, 2, 0]


class _Inp:
    def __init__(self, name, shape, type_="tensor(float)"):
        self.name, self.shape, self.type = name, shape, type_


class _FakeSession:
    def __init__(self, inputs):
        self.inputs, self.feeds = inputs, None

    def get_inputs(self):
        return self.inputs

    def run(self, _out, feeds):
        self.feeds = feeds
        return [np.sin(np.linspace(0, 100, 16000, dtype=np.float32))[None, None, :]]


@pytest.mark.parametrize("inputs", [
    [_Inp("x", [1, "T"], "tensor(int64)"), _Inp("x_length", [1], "tensor(int64)"),
     _Inp("noise_scale", [1]), _Inp("length_scale", [1]), _Inp("noise_scale_w", [1])],
    [_Inp("input", [1, "T"], "tensor(int64)"), _Inp("input_lengths", [1], "tensor(int64)"),
     _Inp("scales", [3])],
])
def test_synth_feeds_model_settings_and_resamples(inputs):
    v = jm.JamaicanVoice()
    v.session = _FakeSession(inputs)
    pcm = v.synth("wa gwaan", 24000)
    assert pcm.dtype == np.int16 and len(pcm) == 24000          # 1 s at 16 kHz -> 1 s at 24 kHz
    f = v.session.feeds
    ids = f[inputs[0].name]
    assert ids.dtype == np.int64 and ids.shape == (1, len(jm.encode("wa gwaan")))
    assert f[inputs[1].name].tolist() == [ids.shape[1]]
    if "scales" in f:
        assert f["scales"].tolist() == pytest.approx([0.667, 1.0, 0.8])
    else:
        assert f["noise_scale"][0] == pytest.approx(0.667) and f["noise_scale_w"][0] == pytest.approx(0.8)


def test_not_downloaded_starts_download_once(monkeypatch, tmp_path):
    monkeypatch.setattr(jm, "model_dir", lambda: tmp_path)
    started = []
    monkeypatch.setattr(jm.threading, "Thread",
                        lambda **k: type("T", (), {"start": lambda s: started.append(k["name"])})())
    v = jm.JamaicanVoice()
    assert not v.ready()
    v._downloading = True
    assert not v.ready()
    assert started == ["jamaican-download"]


@pytest.fixture
def spk(monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(sp.threading, "Thread", lambda *a, **k: type("T", (), {"start": lambda s: None})())
        s = sp.Speaker({"tts_voice": "jamaican"})
    monkeypatch.setattr(sp, "decode", lambda b: np.frombuffer(b, dtype=np.int16))
    return s


def test_speaker_uses_jamaican_voice_when_ready(spk):
    class V:
        def ready(self): return True
        def synth(self, text, rate): return np.ones(10, dtype=np.int16)
    spk._jamaican = V()
    assert len(spk.synth("wa gwaan")) == 10


def test_speaker_falls_back_to_ryan_while_downloading(spk):
    class V:
        def ready(self): return False
    spk._jamaican = V()
    voices = []

    async def fake_edge(text):
        voices.append(text)
        return np.ones(5, dtype=np.int16).tobytes()
    spk._edge = fake_edge
    assert len(spk.synth("hello")) == 5 and voices == ["hello"]


def test_jamaican_personality():
    cfg = {"personality": "jamaican", "user_title": "sir"}
    prompt = personality.system_prompt(cfg)
    assert "Patois" in prompt and '"boss"' in prompt and "easy to read" in prompt
    assert personality.sign_off(cfg, "thanks jarvis") == "Nuh problem!"
    import datetime
    assert greeting.greeting(cfg, datetime.datetime(2026, 1, 1, 9)).startswith("Mawnin, boss")


def test_failed_download_waits_before_retrying(monkeypatch, tmp_path):
    monkeypatch.setattr(jm, "model_dir", lambda: tmp_path)
    calls = []

    def boom():
        calls.append(1)
        raise OSError("offline")
    monkeypatch.setattr(jm, "download", boom)

    class SyncThread:                       # run the download right away
        def __init__(self, target, **k): self.target = target
        def start(self): self.target()
    monkeypatch.setattr(jm.threading, "Thread", SyncThread)
    clock = [1000.0]
    monkeypatch.setattr(jm.time, "monotonic", lambda: clock[0])
    v = jm.JamaicanVoice()
    for _ in range(5):                      # five sentences in a row: one download attempt
        assert not v.ready()
    assert calls == [1]
    clock[0] += v.RETRY_DOWNLOAD_S + 1
    assert not v.ready()
    assert calls == [1, 1]


def test_broken_model_file_is_tried_once(monkeypatch, tmp_path):
    for f in jm.MODEL_FILES:
        (tmp_path / f).write_bytes(b"not a model")
    monkeypatch.setattr(jm, "model_dir", lambda: tmp_path)
    import onnxruntime as ort
    loads = []
    real = ort.InferenceSession

    def counting(*a, **k):
        loads.append(1)
        return real(*a, **k)
    monkeypatch.setattr(ort, "InferenceSession", counting)
    v = jm.JamaicanVoice()
    assert not v.ready() and not v.ready() and not v.ready()
    assert v.broken and loads == [1]


def test_speaker_makes_one_jamaican_voice(spk):
    """Created up front, so the warm-up and the first sentence can't each start a download."""
    first = spk._jamaican
    assert first is not None
    spk._jamaican_voice()
    assert spk._jamaican is first


def test_readable_patois_on_screen_becomes_model_spelling_for_the_voice():
    """The pop-up shows the readable reply; only the voice gets the sound-it-out spelling."""
    shown = "Wah gwaan, boss! Yuh want mi fi check di weather pon yuh computer today?"
    spoken = jm.to_mms_text(shown)
    assert spoken == "wa gwaan bas yu waan mi fi chek di wedda pan yu kompyuuta tudeh"
    assert jm.to_mms_text("Jus ask mi anytime, nuh problem.") == "jos aks mi enitaim no prablem"
    from jarvis.core import greeting as g
    import datetime
    assert set(jm.to_mms_text(g.greeting({"personality": "jamaican"}, datetime.datetime(2026, 1, 1, 9)))) \
        <= set(jm.CHAR_IDS)


def test_phrases_split_at_commas_but_not_numbers():
    assert jm.phrases("Wa gwaan boss, yu taima don; an yu pizza reddi.") == [
        "wa gwaan bas", "yu taim-a don", "an yu pizza reddi"]
    assert len(jm.phrases("It costs 1,000 dollars")) == 1
    assert jm.phrases("Done, !!") == ["don"]


def test_comma_adds_a_pause_between_phrases():
    v = jm.JamaicanVoice()
    v.session = _FakeSession([_Inp("x", [1, "T"], "tensor(int64)"), _Inp("x_length", [1], "tensor(int64)")])
    one = v.synth("wa gwaan", 24000)
    two = v.synth("wa gwaan, wa gwaan", 24000)
    gap = int(jm.PHRASE_PAUSE_S * 24000)
    assert len(two) == pytest.approx(2 * len(one) + gap, abs=200)
    mid = len(two) // 2
    assert np.abs(two[mid - gap // 4: mid + gap // 4]).max() == 0      # real silence in the middle


def test_resample_keeps_treble_without_false_tones():
    t = np.arange(16000) / 16000
    tone = np.sin(2 * np.pi * 7000 * t).astype(np.float32)
    y = jm.resample(tone, 24000)[2000:-2000]
    assert np.sqrt(np.mean(y ** 2)) / np.sqrt(0.5) > 0.95                # 7 kHz not dulled
    spec = np.abs(np.fft.rfft(y * np.hanning(len(y))))
    f = np.fft.rfftfreq(len(y), 1 / 24000)
    assert spec[f > 8500].max() / spec.max() < 10 ** (-60 / 20)          # no mirror tone above 8 kHz
