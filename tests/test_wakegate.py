"""Wake word gate: the score has to stay high for a few frames in a row (one-frame spikes are near-misses)."""
from jarvis.core.voice import wakegate as W


def test_threshold_follows_the_slider():
    assert W.threshold(0.5) == 0.5
    assert abs(W.threshold(0.1) - 0.9) < 1e-9          # slider all the way down
    assert abs(W.threshold(0.9) - 0.1) < 1e-9
    assert abs(W.threshold(0.0) - 0.95) < 1e-9         # clamped
    assert W.threshold("junk") == 0.5


def test_patience_is_stricter_at_the_strict_end():
    assert W.patience(0.5) == 2 and W.patience(0.9) == 2 and W.patience(0.25) == 2
    assert W.patience(0.2) == 3 and W.patience(0.1) == 3
    assert W.patience(None) == 2


def test_one_frame_spike_does_not_wake():
    g = W.WakeGate()
    # "Hey Charles" in the tests: one frame at 0.91, nothing either side
    assert [g.feed(s, 0.9, 2) for s in (0.1, 0.91, 0.2, 0.1)] == [False] * 4


def test_held_score_wakes():
    g = W.WakeGate()
    assert [g.feed(s, 0.5, 2) for s in (0.1, 0.7, 0.95)] == [False, False, True]
    assert abs(g.held(2) - 0.7) < 1e-9


def test_strict_needs_three_frames_and_reset_breaks_a_run():
    g = W.WakeGate()
    assert [g.feed(s, 0.9, 3) for s in (0.97, 0.95)] == [False, False]   # "Hey Travis": 2 frames
    assert g.feed(0.93, 0.9, 3)
    g.feed(0.95, 0.9, 2)
    g.reset()
    assert not g.feed(0.95, 0.9, 2)                     # a gap (Jarvis talking) starts a new run


def test_sustained_matches_the_gate():
    scores = [0.0, 0.3, 0.91, 0.2, 0.6, 0.8, 0.7, 0.1]
    assert W.sustained(scores, 1) == 0.91
    assert W.sustained(scores, 2) == 0.7
    assert W.sustained(scores, 3) == 0.6
    assert W.sustained([], 2) == 0.0
