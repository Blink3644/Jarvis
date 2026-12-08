"""Windows stand-in for piper-phonemize (Linux/macOS wheels only): the same espeak-ng phonemes via piper-tts."""
from piper.phonemize_espeak import EspeakPhonemizer

_P = None


def phonemize_espeak(text, voice):
    global _P
    if _P is None:
        _P = EspeakPhonemizer()
    return _P.phonemize(voice, text)
