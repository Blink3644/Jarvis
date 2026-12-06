"""'Say your wake phrase' step: cut the mic stream into separate takes, one per time the user says the phrase.

Fed the same 80 ms, 16 kHz frames the voice loop reads (no second microphone stream). A take starts when the
sound rises clearly above the room's own noise and ends after a short quiet gap; very short or very long ones
(a cough, someone talking) are dropped. Each kept take is padded with a little quiet so it sounds natural.
"""
import wave
from collections import deque
from pathlib import Path

import numpy as np

RATE = 16000
FRAME_MS = 80
PAD_FRAMES = 3            # 240 ms of quiet kept before and after each take
END_QUIET_FRAMES = 6      # 480 ms of quiet ends a take
MIN_MS, MAX_MS = 400, 3000


def rms(frame) -> float:
    a = np.asarray(frame, dtype=np.float32)
    return float(np.sqrt(np.mean(a * a))) if a.size else 0.0


class Takes:
    """feed(frame) -> a finished take (int16 array) or None."""

    def __init__(self):
        self.floor = 200.0              # room noise, learned as we go
        self.before = deque(maxlen=PAD_FRAMES)
        self.take = None
        self.quiet = 0
        self.skipping = False           # dropped a too-long take: wait for quiet before the next one

    def loud(self, level: float) -> bool:
        return level > max(3.5 * self.floor, 600.0)

    def feed(self, frame):
        frame = np.asarray(frame, dtype=np.int16).reshape(-1)
        level = rms(frame)
        if self.skipping:
            self.quiet = 0 if self.loud(level) else self.quiet + 1
            self.skipping = self.quiet < END_QUIET_FRAMES
            return None
        if self.take is None:
            if self.loud(level):
                self.take, self.quiet = list(self.before) + [frame], 0
                self.before.clear()
                return None
            self.floor = 0.95 * self.floor + 0.05 * level if level < 4 * self.floor else self.floor
            self.before.append(frame)
            return None
        self.take.append(frame)
        self.quiet = 0 if self.loud(level) else self.quiet + 1
        if len(self.take) * FRAME_MS > MAX_MS + 2 * PAD_FRAMES * FRAME_MS:
            self.take, self.skipping, self.quiet = None, True, 0     # too long: talking, not the phrase
            return None
        if self.quiet < END_QUIET_FRAMES:
            return None
        frames = self.take[:len(self.take) - self.quiet + PAD_FRAMES]
        self.take = None
        voiced_ms = (len(frames) - 2 * PAD_FRAMES) * FRAME_MS
        if voiced_ms < MIN_MS:
            return None                 # a click or a cough
        return np.concatenate(frames)


def save(audio, path: Path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(np.asarray(audio, dtype=np.int16).tobytes())
