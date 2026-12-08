"""When does a wake-word score count as "Hey Jarvis"? Pure logic (no audio libraries), unit tested.

openWakeWord gives a score (0..1) every 80 ms. A real "Hey Jarvis" stays high for several frames in a row
(5-8 frames over 0.5 in tests with 8 voices), but words that only sound a bit like it ("Hey Charles",
"Hey Travis") can spike for a single frame, even to 0.9+. So the sensitivity slider alone can't stop those:
we also need the score to stay high for a few frames in a row ("patience", an option openWakeWord itself
offers). See NOTES.md "Wake word tuning" for the measurements.
"""
from collections import deque

MIN_SENS, MAX_SENS = 0.05, 0.95
STRICT_SENS = 0.2        # at or below this (the strict end of the slider) ask for one more frame


def threshold(sensitivity) -> float:
    """Score a frame needs. Slider 0.1 (strict) .. 0.9 (very sensitive) -> 0.9 .. 0.1."""
    try:
        s = float(sensitivity)
    except (TypeError, ValueError):
        s = 0.5
    return 1.0 - min(MAX_SENS, max(MIN_SENS, s))


def patience(sensitivity) -> int:
    """Frames in a row (80 ms each) that must reach the threshold.

    2 everywhere: cut every one-frame spike in tests and missed no real "Hey Jarvis", clean or with noise.
    3 at the strict end: also cut the one near-miss ("Hey Travis") that stayed high for 2 frames; it costs
    some wakes in loud noise, which is the trade the user asks for by turning sensitivity right down.
    """
    try:
        s = float(sensitivity)
    except (TypeError, ValueError):
        s = 0.5
    return 3 if s <= STRICT_SENS + 1e-9 else 2


def sustained(scores, frames: int) -> float:
    """Best score held for `frames` frames in a row (the lowest of the best run): what the gate compares."""
    scores = list(scores)
    if frames <= 1:
        return max(scores, default=0.0)
    best = 0.0
    for i in range(len(scores) - frames + 1):
        best = max(best, min(scores[i:i + frames]))
    return best


class WakeGate:
    """Feed one score per 80 ms frame; `feed` says when the wake word counts as heard."""

    def __init__(self):
        self.recent: deque = deque(maxlen=3)

    def reset(self):
        self.recent.clear()

    def feed(self, score: float, need: float, frames: int) -> bool:
        self.recent.append(float(score))
        last = list(self.recent)[-frames:]
        return len(last) >= frames and min(last) >= need

    def held(self, frames: int) -> float:
        """Score held over the last `frames` frames (for the log and "Test wake word")."""
        last = list(self.recent)[-frames:]
        return min(last) if len(last) >= frames else 0.0
