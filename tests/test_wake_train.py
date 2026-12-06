"""Make my own wake word: the parts that don't need the 20 GB training kit."""
import json
import wave

import numpy as np
import pytest

from jarvis.core.voice.wake_train import kit, record


def test_model_name_is_a_safe_file_name():
    assert kit.model_name("Hey, Computer!") == "hey_computer"
    assert kit.model_name("  ok   jarvis 2 ") == "ok_jarvis_2"
    assert kit.model_name("!!!") == "wake_word"


@pytest.mark.parametrize("phrase,ok", [
    ("hey computer", True), ("okay friday", True), ("", False), ("hi", False),
    ("hey computer 2", False), ("one two three four five six", False),
])
def test_check_phrase(phrase, ok):
    assert (kit.check_phrase(phrase) is None) is ok


def test_overall_progress_runs_through_every_stage_in_order():
    seen = [kit.overall(stage, d, 10) for stage, _, _ in kit.STAGES for d in (0, 5, 10)]
    assert seen == sorted(seen)
    assert seen[0] == 0.0 and abs(seen[-1] - 1.0) < 1e-9
    assert kit.overall("finished") == 1.0 and kit.overall("nonsense") == 0.0


def test_time_left_waits_for_enough_progress_then_rounds():
    assert "Working out" in kit.time_left(0.01, 600)
    assert kit.time_left(0.5, 30 * 60) == "About 30 minutes left"
    assert kit.time_left(0.25, 60 * 60) == "About 3 hours left"
    assert kit.time_left(0.99, 3600) == "Almost done"


def test_stage_lines_mark_done_now_and_todo():
    lines = kit.stage_lines("features")
    states = [s for s, _ in lines]
    i = states.index("now")
    assert set(states[:i]) == {"done"} and set(states[i + 1:]) == {"todo"}
    assert all(s == "done" for s, _ in kit.stage_lines("finished"))


def test_estimate_names_the_hardware():
    text = " ".join(kit.estimate_lines(cores=8))
    assert "no graphics card needed" in text.lower()
    assert "GB" in text


def test_kit_ready_needs_the_right_version(tmp_path, monkeypatch):
    monkeypatch.setattr(kit, "home", lambda: tmp_path)
    assert not kit.kit_ready()
    py = kit.kit_python()
    py.parent.mkdir(parents=True)
    py.write_text("")
    (tmp_path / "kit.json").write_text(json.dumps({"version": kit.KIT_VERSION - 1}))
    assert not kit.kit_ready()
    (tmp_path / "kit.json").write_text(json.dumps({"version": kit.KIT_VERSION}))
    assert kit.kit_ready()


def test_trainer_reports_progress_and_installs_the_model(tmp_path, monkeypatch):
    """The background run reads the worker's progress lines and finishes with the model switched in."""
    monkeypatch.setattr(kit, "home", lambda: tmp_path)
    monkeypatch.setattr(kit, "kit_ready", lambda: True)
    monkeypatch.setattr(kit, "free_gb", lambda p: 100.0)
    model = tmp_path / "out.onnx"
    model.write_bytes(b"x")
    lines = [{"stage": "voices", "done": 5, "total": 10}, {"stage": "features", "done": 1, "total": 4},
             {"stage": "finished", "model": str(model), "report": {"my_voice": "4 of 4"}}]

    class FakeProc:
        stdout = iter(json.dumps(m) + "\n" for m in lines)

        def wait(self):
            return 0

        def poll(self):
            return 0

    monkeypatch.setattr(kit.subprocess, "Popen", lambda *a, **k: FakeProc())
    monkeypatch.setattr(kit, "install_model", lambda src, phrase: "hey_computer.onnx")
    stages, done = [], []
    t = kit.Trainer(on_change=lambda s: stages.append(s.stage), on_done=done.append)
    t.start("Hey  Computer", None)
    t.thread.join(5)
    assert done and done[0].stage == "finished" and done[0].model == "hey_computer.onnx"
    assert stages[:3] == ["setup", "voices", "features"]
    assert not t.state_file().exists()          # nothing left to carry on with


def test_unfinished_run_is_resumed(tmp_path, monkeypatch):
    monkeypatch.setattr(kit, "home", lambda: tmp_path)
    t = kit.Trainer()
    t.state_file().write_text(json.dumps({"phrase": "hey computer", "my_voice": ""}))
    started = []
    monkeypatch.setattr(t, "start", lambda phrase, voice: started.append((phrase, voice)))
    t.resume()
    assert started == [("hey computer", None)]


def test_failed_run_says_why(tmp_path, monkeypatch):
    monkeypatch.setattr(kit, "home", lambda: tmp_path)
    monkeypatch.setattr(kit, "free_gb", lambda p: 1.0)
    done = []
    t = kit.Trainer(on_done=done.append)
    t.start("hey computer", None)
    t.thread.join(5)
    assert done[0].stage == "failed" and "GB" in done[0].error


# ---- recording takes
def tone(ms, amp, rng):
    n = int(16 * ms)
    t = np.arange(n) / 16000
    return (amp * np.sin(2 * np.pi * 220 * t) + rng.normal(0, 40, n)).astype(np.int16)


def frames_of(audio):
    return [audio[i:i + 1280] for i in range(0, len(audio) - 1279, 1280)]


def run_takes(parts):
    rng = np.random.default_rng(0)
    audio = np.concatenate([tone(ms, amp, rng) for ms, amp in parts])
    cut = record.Takes()
    return [t for f in frames_of(audio) if (t := cut.feed(f)) is not None]


def test_takes_cuts_each_phrase_and_pads_it():
    quiet, said = (1500, 0), (800, 6000)
    takes = run_takes([quiet, said, quiet, said, quiet, said, quiet])
    assert len(takes) == 3
    for t in takes:
        assert 0.9 <= len(t) / 16000 <= 1.5        # 0.8 s phrase + a little quiet each side


def test_takes_drops_clicks_and_long_talking():
    quiet = (1500, 0)
    assert run_takes([quiet, (160, 8000), quiet]) == []            # a click
    assert run_takes([quiet, (6000, 6000), quiet]) == []           # someone talking


def test_save_writes_16k_mono_wav(tmp_path):
    p = tmp_path / "a" / "take.wav"
    record.save(np.zeros(1600, np.int16), p)
    with wave.open(str(p)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getnframes()) == (16000, 1, 1600)

