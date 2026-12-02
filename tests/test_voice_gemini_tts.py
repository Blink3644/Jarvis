"""Gemini Jamaican voice: quota rotation, streaming fallback, and the Speaker's batching/fallback.
Fake Gemini client only; no network."""
import queue
from types import SimpleNamespace as NS

import numpy as np
import pytest

from jarvis.core.voice import gemini_tts as gt
from jarvis.core.voice import speaker as sp


def _resp(samples=4, rate=24000):
    data = np.arange(samples, dtype=np.int16).tobytes()
    part = NS(inline_data=NS(data=data, mime_type=f"audio/L16;codec=pcm;rate={rate}"))
    return NS(candidates=[NS(content=NS(parts=[part]))])


class QuotaError(Exception):
    def __init__(self, per_day=True):
        super().__init__("429 RESOURCE_EXHAUSTED " + ("GenerateRequestsPerDayPerProjectPerModel" if per_day
                                                      else "GenerateRequestsPerMinutePerProjectPerModel"))


class FakeModels:
    def __init__(self, behaviour):
        self.behaviour, self.calls = behaviour, []    # model -> "ok" | "day" | "minute" | "nostream"

    def _do(self, model, stream):
        self.calls.append((model, stream))
        b = self.behaviour.get(model, "ok")
        if b == "day":
            raise QuotaError(True)
        if b == "minute":
            raise QuotaError(False)
        if b == "nostream" and stream:
            raise ValueError("streaming not supported for audio")
        return _resp()

    def generate_content_stream(self, model, contents, config):
        r = self._do(model, True)
        yield r
        yield r

    def generate_content(self, model, contents, config):
        return self._do(model, False)


def voice(behaviour, now=1000.0):
    models = FakeModels(behaviour)
    clock = {"t": now}
    v = gt.GeminiVoice(lambda: "key", clock=lambda: clock["t"], next_reset=lambda: clock["t"] + 3600,
                       client_factory=lambda k: NS(models=models))
    v._config = lambda speaker: None
    return v, models, clock


def test_streams_chunks_from_first_model():
    v, m, _ = voice({})
    chunks = list(v.stream("Wah gwaan", 24000))
    assert len(chunks) == 2 and all(c.dtype == np.int16 for c in chunks)
    assert m.calls == [(gt.MODELS[0], True)]


def test_daily_quota_moves_to_next_model_and_stays_skipped():
    v, m, clock = voice({gt.MODELS[0]: "day"})
    assert list(v.stream("hi", 24000))
    assert [c[0] for c in m.calls] == [gt.MODELS[0], gt.MODELS[1]]
    m.calls.clear()
    clock["t"] += 600                                   # still the same day
    list(v.stream("hi", 24000))
    assert m.calls[0][0] == gt.MODELS[1]
    clock["t"] += 3600                                  # after the reset it's tried again
    m.calls.clear()
    list(v.stream("hi", 24000))
    assert m.calls[0][0] == gt.MODELS[0]


def test_minute_limit_blocks_for_a_minute_only():
    v, m, clock = voice({gt.MODELS[0]: "minute"})
    list(v.stream("hi", 24000))
    assert v.blocked[gt.MODELS[0]] == pytest.approx(clock["t"] + gt.MINUTE_BLOCK_S)


def test_all_used_up_raises():
    v, _, _ = voice({m: "day" for m in gt.MODELS})
    with pytest.raises(gt.QuotaUsedUp):
        list(v.stream("hi", 24000))


def test_no_streaming_falls_back_to_whole_clip_once():
    v, m, _ = voice({gt.MODELS[0]: "nostream"})
    assert list(v.stream("hi", 24000))
    assert m.calls == [(gt.MODELS[0], True), (gt.MODELS[0], False)]
    m.calls.clear()
    list(v.stream("hi", 24000))
    assert m.calls == [(gt.MODELS[0], False)]           # remembered


def test_other_rates_are_resampled():
    pcm = np.zeros(1000, np.int16)
    assert len(gt.resample_int16(pcm, 16000, 24000)) == 1500


def test_wav_header_is_skipped():
    body = np.array([1, 2, 3], np.int16).tobytes()
    wav = b"RIFF" + b"\0" * 32 + b"data" + len(body).to_bytes(4, "little") + body
    assert gt._pcm(NS(inline_data=NS(data=wav))).tolist() == [1, 2, 3]


@pytest.fixture
def spk(monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(sp.threading, "Thread", lambda *a, **k: type("T", (), {"start": lambda s: None})())
        s = sp.Speaker({"tts_voice": gt.VOICE_ID}, get_key=lambda: "key")
    return s


def test_speaker_batches_queued_sentences_into_one_request(spk):
    sent = []

    class G:
        def stream(self, text, rate, speaker, cancelled):
            sent.append(text)
            yield np.ones(5, np.int16)
            yield np.ones(5, np.int16)
    spk._gemini = G()
    for t in ("One.", "Two.", "Three."):
        spk.say(t)
    gen, first = spk.say_q.get_nowait()
    text = spk._take_queued(gen, first)
    assert spk._gemini_say(gen, text)
    assert sent == ["One. Two. Three."]
    assert spk.play_q.qsize() == 2 and spk.pending == 2      # one per chunk; sentences released


def test_speaker_falls_back_when_gemini_is_used_up(spk):
    class G:
        def stream(self, *a, **k):
            raise gt.QuotaUsedUp()
            yield
    spk._gemini = G()
    spk.say("Hello.")
    gen, text = spk.say_q.get_nowait()
    assert spk._gemini_say(gen, text) is False and spk.play_q.qsize() == 0 and spk.pending == 1


def test_interrupt_stops_gemini_playback(spk):
    class G:
        def stream(self, text, rate, speaker, cancelled):
            yield np.ones(5, np.int16)
            spk.interrupt()
            yield np.ones(5, np.int16)
    spk._gemini = G()
    spk.say("Hello.")
    gen, text = spk.say_q.get_nowait()
    assert spk._gemini_say(gen, text)
    assert spk.play_q.qsize() == 0 and spk.pending == 0


def test_accent_goes_in_style_for_3_8_models_not_in_the_spoken_text():
    c = gt._contents("gemini-3.8-flash-tts", "Wah gwaan.")
    part = c[0]["parts"][0]
    assert part["text"] == "Wah gwaan." and "Jamaican" in part["speech_metadata"]["style"]
    old = gt._contents("gemini-2.5-flash-preview-tts", "Wah gwaan.")
    assert old.endswith("Wah gwaan.") and "Jamaican" in old
