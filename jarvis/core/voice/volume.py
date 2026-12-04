"""Jarvis's own voice volume (cfg "voice_volume", 0-100 %), separate from the Windows (PC) volume.

The speaker scales every sound it plays (speech, the listening beep, Live replies, jumpscare sounds) just
before it goes to the sound card, so a change from the settings slider or a voice command is heard at once.
"""
import numpy as np

DEFAULT = 100


def clamp(value) -> int:
    """A whole percent from 0 to 100. Anything that isn't a number means the default (full volume)."""
    if isinstance(value, bool):
        return DEFAULT
    try:
        return max(0, min(100, int(round(float(value)))))
    except (TypeError, ValueError):
        return DEFAULT


def gain(percent) -> float:
    """How much to multiply the samples by. Squared, because ears hear loudness, not amplitude:
    50 % is about -12 dB, which sounds roughly half as loud (the same idea as Windows' volume taper)."""
    return (clamp(percent) / 100) ** 2


def scale(pcm: np.ndarray, percent) -> np.ndarray:
    """int16 samples at this volume. Full volume returns the same array (no copy)."""
    g = gain(percent)
    if g >= 1.0:
        return pcm
    return (pcm.astype(np.float32) * g).astype(np.int16)
