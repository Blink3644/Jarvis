"""Jamaican voice through Google's Gemini speech models (online). Picked by the owner over Chatterbox
re-voicing on 2026-12-02 (round 5 A/B clips): clean studio sound instead of the local model's buzz.

Gemini reads the reply as it is shown on screen (readable light Patois), told to use a relaxed
Jamaican accent. Speech output needs the v1beta API (the default endpoint rejects speechConfig).

Free-tier limits aren't published; developers measured about 100 requests a day and ~10 a minute
per speech model (Sep 2026), and paying didn't raise them. So:
- the Speaker sends one request per batch of queued sentences (usually 2 per reply), not per sentence;
- each speech model has its own daily counter, so a model that answers 429 is skipped until the
  quota resets (midnight Pacific; 60 s for a per-minute limit) and the next one in MODELS is tried;
- when all are used up, or there is no internet, the caller falls back to the local Jamaican voice.
"""
import logging
import re
import threading
import time

import numpy as np

log = logging.getLogger(__name__)

VOICE_ID = "jamaican-gemini"          # value of cfg["tts_voice"] that picks this voice
MODELS = ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview",
          "gemini-2.5-flash-preview-tts")   # all free of charge; seen on the owner's key 2026-12-02
DEFAULT_SPEAKER = "Charon"            # Gemini prebuilt voice (round 5 clip); cfg "gemini_tts_voice"
STYLE = ("warm, relaxed, natural Jamaican accent, like a friendly man from Kingston talking to a friend; "
         "keep the Patois words as they are")
# Gemini 3.8 speech models read ALL text aloud (seen 2026-12-02: "Wah gwaan." gave 14 s of speech), so
# the accent goes in speech_metadata.style. Older models take the direction inside the text instead.
PROMPT = "Read this aloud in a " + STYLE + ". Only read the text, add nothing:\n\n"
MINUTE_BLOCK_S = 60
TIMEOUT_MS = 20_000


class QuotaUsedUp(Exception):
    """Every Gemini speech model is over its limit right now."""


def _pcm_rate(mime: str) -> int:
    m = re.search(r"rate=(\d+)", mime or "")
    return int(m.group(1)) if m else 24000


def _is_quota(e: Exception) -> bool:
    s = f"{getattr(e, 'code', '')} {e}"
    return "429" in s or "RESOURCE_EXHAUSTED" in s or "quota" in s.lower()


def _per_day(e: Exception) -> bool:
    return "PerDay" in str(e) or "per day" in str(e).lower()


def resample_int16(pcm: np.ndarray, rate: int, out_rate: int) -> np.ndarray:
    if rate == out_rate or not len(pcm):
        return pcm
    n = int(round(len(pcm) * out_rate / rate))
    x = np.interp(np.linspace(0, len(pcm) - 1, n), np.arange(len(pcm)), pcm.astype(np.float32))
    return np.clip(x, -32768, 32767).astype(np.int16)


class GeminiVoice:
    def __init__(self, get_key, clock=time.time, next_reset=None, client_factory=None):
        self.get_key = get_key
        self.clock = clock
        self._next_reset = next_reset
        self._client_factory = client_factory
        self.blocked: dict[str, float] = {}     # model -> clock() time it may be tried again
        self._client = None
        self._client_key = None
        self._stream_ok = True                  # streaming speech not supported -> whole clip
        self._lock = threading.Lock()

    # ---------- quota ----------
    def _reset_time(self) -> float:
        if self._next_reset:
            return self._next_reset()
        from ..usage import next_reset
        return next_reset().timestamp()

    def available(self) -> list[str]:
        now = self.clock()
        return [m for m in MODELS if self.blocked.get(m, 0) <= now]

    def _block(self, model: str, e: Exception):
        until = self._reset_time() if _per_day(e) else self.clock() + MINUTE_BLOCK_S
        self.blocked[model] = until
        log.info("Gemini voice: %s is over its %s limit; trying the next speech model",
                 model, "daily" if _per_day(e) else "per-minute")

    # ---------- requests ----------
    def _get_client(self):
        key = self.get_key()
        if not key:
            raise RuntimeError("no Gemini key")
        with self._lock:
            if self._client is None or key != self._client_key:
                if self._client_factory:
                    self._client = self._client_factory(key)
                else:
                    from google import genai
                    from google.genai import types
                    self._client = genai.Client(api_key=key, http_options=types.HttpOptions(
                        api_version="v1beta", timeout=TIMEOUT_MS))
                self._client_key = key
            return self._client

    def _config(self, speaker: str):
        from google.genai import types
        return types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=speaker))))

    def stream(self, text: str, out_rate: int, speaker: str = DEFAULT_SPEAKER, cancelled=lambda: False):
        """Yield int16 audio chunks at out_rate as they arrive. Raises QuotaUsedUp when every speech
        model is over its limit, or the API error when Gemini can't be reached (caller falls back)."""
        client = self._get_client()
        config = self._config(speaker)
        for model in self.available():
            contents = _contents(model, text)
            got_audio = False
            try:
                if self._stream_ok:
                    try:
                        parts = (p for ch in client.models.generate_content_stream(
                            model=model, contents=contents, config=config) for p in _parts(ch))
                        for p in parts:
                            if cancelled():
                                return
                            got_audio = True
                            yield resample_int16(_pcm(p), _pcm_rate(p.inline_data.mime_type), out_rate)
                        if got_audio:
                            return
                    except Exception as e:
                        if _is_quota(e) or got_audio:
                            raise
                        log.info("Gemini voice: streaming not available (%s); using whole clips", e)
                        self._stream_ok = False
                r = client.models.generate_content(model=model, contents=contents, config=config)
                for p in _parts(r):
                    got_audio = True
                    yield resample_int16(_pcm(p), _pcm_rate(p.inline_data.mime_type), out_rate)
                if got_audio:
                    return
                raise RuntimeError(f"{model} returned no audio")
            except Exception as e:
                if _is_quota(e) and not got_audio:
                    self._block(model, e)
                    continue
                raise
        raise QuotaUsedUp()


def _contents(model: str, text: str):
    if "3.8" in model:
        return [{"role": "user", "parts": [{"text": text, "speech_metadata": {"style": STYLE}}]}]
    return PROMPT + text


def _parts(resp):
    for c in getattr(resp, "candidates", None) or []:
        for p in getattr(getattr(c, "content", None), "parts", None) or []:
            if getattr(p, "inline_data", None) and p.inline_data.data:
                yield p


def _pcm(part) -> np.ndarray:
    data = part.inline_data.data
    if data[:4] == b"RIFF":                         # a WAV file: skip to the "data" chunk
        i = data.find(b"data")
        data = data[i + 8:] if i >= 0 else data[44:]
    return np.frombuffer(data[: len(data) // 2 * 2], dtype=np.int16).copy()
