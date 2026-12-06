"""Local backup brain (Ollama) and the per-PC speed estimates. No network, no Ollama needed."""
import numpy as np
import pytest

from jarvis.core import hardware, local_brain, providers
from jarvis.core.hardware import PC, Gpu
from jarvis.core.registry import Registry
from jarvis.pc import listen

RX7900 = PC([Gpu("AMD Radeon RX 7900 XT", 20.0)], 32, 24)
NO_GPU = PC([Gpu("Intel(R) UHD Graphics 770", 0.1)], 16, 16)


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(hardware.paths, "data_dir", lambda: tmp_path)


def test_which_cards_count():
    assert Gpu("AMD Radeon RX 7900 XT", 20).discrete
    assert Gpu("NVIDIA GeForce RTX 4070", 12).discrete
    assert Gpu("Intel(R) Arc(TM) A770 Graphics", 16).discrete
    assert not Gpu("Intel(R) Arc(TM) Graphics", 0.1).discrete       # built into Core Ultra processors
    assert not Gpu("AMD Radeon(TM) Graphics", 0.5).discrete          # built into Ryzen processors
    assert not Gpu("Intel(R) UHD Graphics", 0.1).discrete
    pc = PC([Gpu("Intel(R) UHD Graphics", 0.1), Gpu("NVIDIA GeForce RTX 3060", 12)], 16, 12)
    assert pc.gpu.name == "NVIDIA GeForce RTX 3060"
    assert NO_GPU.gpu is None


def test_registry_memory_size_formats():
    assert hardware._reg_size(20 * 1024 ** 3) == 20
    assert hardware._reg_size((8 * 1024 ** 3).to_bytes(8, "little")) == 8
    assert hardware._reg_size(None) == 0


def test_plan_fits_each_pc():
    big = hardware.plan_brain(RX7900)
    assert big.model == "qwen3.5:9b" and big.on_gpu and big.seconds < 4
    mid = hardware.plan_brain(PC([Gpu("NVIDIA GeForce RTX 3050", 8)], 16, 12))
    assert mid.model == "qwen3.5:4b" and mid.on_gpu
    cpu = hardware.plan_brain(NO_GPU)
    assert cpu.model == "qwen3.5:4b" and not cpu.on_gpu and cpu.seconds > big.seconds * 3
    assert hardware.plan_brain(PC([], 8, 8)).model == "qwen3.5:2b"
    assert hardware.plan_brain(PC([], 4, 4)).model == ""


def test_estimate_text_names_the_pc_and_says_rough():
    t = hardware.brain_estimate_text(RX7900)
    assert "Rough estimate" in t and "RX 7900 XT" in t and "graphics card" in t and "6.6 GB" in t
    assert "processor" in hardware.brain_estimate_text(NO_GPU)
    assert "8 GB of RAM" in hardware.brain_estimate_text(PC([], 4, 4))


def test_measured_numbers_replace_the_guess():
    m = {"model": "qwen3.5:9b", "prompt_tps": 1000.0, "reply_tps": 60.0, "load_s": 3.0, "on_gpu": True}
    plan = hardware.plan_brain(RX7900, m)
    assert plan.measured and plan.seconds == pytest.approx(2000 / 1000 + 60 / 60)
    assert plan.first_seconds == pytest.approx(plan.seconds + 3)
    assert "Measured on this PC" in hardware.brain_estimate_text(RX7900, m)
    # numbers measured for another model don't count
    assert not hardware.plan_brain(RX7900, {**m, "model": "qwen3.5:2b"}).measured


def test_perf_file_round_trip():
    assert hardware.measured("brain") == {}
    hardware.save_measured("brain", {"model": "x", "reply_tps": 5})
    hardware.save_measured("listen", {"engine": "cpu", "s_per_audio_s": 0.05})
    assert hardware.measured("brain")["reply_tps"] == 5 and hardware.measured("listen")["engine"] == "cpu"


def test_listen_estimate():
    s, real = hardware.listen_seconds(RX7900, {"stt_gpu": True}, 45)
    assert s == pytest.approx(1.2) and not real                     # two 30 s windows
    s, real = hardware.listen_seconds(RX7900, {"stt_gpu": True}, 10, {"engine": "gpu", "s_per_audio_s": 0.02})
    assert s == pytest.approx(0.2) and real
    assert "more accurate" in hardware.listen_estimate_text(RX7900, {})          # tip: GPU speech is off
    assert "more accurate" not in hardware.listen_estimate_text(NO_GPU, {})       # no card to suggest


# ------------------------------------------------------------------ provider list entry
def test_entry_goes_last_once():
    gem = dict(providers.GEMINI_ENTRY)
    groq = providers.new_entry("groq")
    lst = local_brain.with_local_brain([gem, groq])
    assert [e["id"] for e in lst] == ["gemini", "groq", "ollama"]
    e = lst[-1]
    assert e["local_brain"] and e["images"] and e["models"] == [local_brain.MODEL_NAME]
    assert e["reasoning_effort"] == "none" and e["timeout_s"] >= 60
    # set up again with it moved to the top and switched off: back to the bottom, on, not doubled
    again = local_brain.with_local_brain([{**e, "enabled": False}, gem, groq])
    assert [x["id"] for x in again] == ["gemini", "groq", "ollama"] and again[-1]["enabled"]
    assert local_brain.is_set_up({"providers": again}) and not local_brain.is_set_up({"providers": [gem]})


def test_own_ollama_entry_keeps_its_id():
    mine = providers.new_entry("ollama")
    lst = local_brain.with_local_brain([dict(providers.GEMINI_ENTRY), mine])
    assert [e["id"] for e in lst] == ["gemini", "ollama", "ollama2"]


def test_adapter_turns_thinking_off_and_unloads(monkeypatch):
    sent, unloads = {}, []
    monkeypatch.setattr(providers, "_http", lambda url, h, body, t: sent.update(url=url, body=body) or
                        {"choices": [{"message": {"content": "Hello"}}]})
    monkeypatch.setattr(local_brain, "schedule_unload", lambda base, model: unloads.append((base, model)))
    e = local_brain.make_entry()
    parts = providers.make_adapter(e).generate("", local_brain.MODEL_NAME, "sys", [], [])
    assert parts[0].text == "Hello" and sent["body"]["reasoning_effort"] == "none"
    assert sent["url"] == "http://localhost:11434/v1/chat/completions"
    assert unloads == [("http://localhost:11434/v1", local_brain.MODEL_NAME)]
    # other providers: no extra field, no unload
    sent.clear()
    providers.make_adapter(providers.new_entry("groq")).generate("k", "m", "sys", [], [])
    assert "reasoning_effort" not in sent["body"] and len(unloads) == 1


def test_unload_timer_restarts(monkeypatch):
    calls = []
    monkeypatch.setattr(local_brain, "unload", lambda model, host: calls.append((model, host)))
    local_brain.schedule_unload("http://localhost:11434/v1", "m", after_s=0.2)
    local_brain.schedule_unload("http://localhost:11434/v1", "m", after_s=0.05)    # the newer one wins
    import time
    time.sleep(0.4)
    assert calls == [("m", "http://localhost:11434")]


def test_benchmark_math(monkeypatch):
    def fake(path, body=None, timeout=10.0, host=local_brain.HOST):
        if path == "/api/generate":
            assert body["think"] is False and body["stream"] is False
            return {"prompt_eval_count": 1500, "prompt_eval_duration": 1_000_000_000, "eval_count": 60,
                    "eval_duration": 500_000_000, "load_duration": 4_000_000_000}
        if path == "/api/ps":
            return {"models": [{"name": "jarvis-local:latest", "size": 10, "size_vram": 10}]}
        return {}
    monkeypatch.setattr(local_brain, "_call", fake)
    m = local_brain.benchmark()
    assert m == {"prompt_tps": 1500.0, "reply_tps": 120.0, "load_s": 4.0, "on_gpu": True}


def test_setup_steps_in_order(monkeypatch):
    steps = []
    monkeypatch.setattr(local_brain, "is_running", lambda: False)
    monkeypatch.setattr(local_brain, "exe_path", lambda: None)
    monkeypatch.setattr(local_brain, "install", lambda p: steps.append("install"))
    monkeypatch.setattr(local_brain, "start", lambda: steps.append("start"))
    monkeypatch.setattr(local_brain, "has_model", lambda m: False)
    monkeypatch.setattr(local_brain, "pull", lambda m, p: steps.append(("pull", m)))
    monkeypatch.setattr(local_brain, "create", lambda m: steps.append(("create", m)))
    monkeypatch.setattr(local_brain, "benchmark", lambda name: steps.append("bench") or
                        {"prompt_tps": 900.0, "reply_tps": 70.0, "load_s": 3.0, "on_gpu": True})
    monkeypatch.setattr(local_brain, "unload", lambda *a: steps.append("unload"))
    said = []
    m = local_brain.setup(lambda text, frac: said.append(text), pc=RX7900)
    assert steps == ["install", "start", ("pull", "qwen3.5:9b"), ("create", "qwen3.5:9b"), "bench", "unload"]
    assert m["model"] == "qwen3.5:9b" and hardware.measured("brain")["reply_tps"] == 70.0
    assert said and all(isinstance(s, str) for s in said)


def test_setup_refuses_tiny_pc():
    with pytest.raises(local_brain.SetupError, match="8 GB"):
        local_brain.setup(lambda *a: None, pc=PC([], 4, 4))


def test_brain_gives_local_brain_its_longer_timeout():
    from google.genai import types
    from jarvis.core import config
    from jarvis.core.brain import Brain
    seen = {}

    class A:
        def generate(self, key, model, system, contents, tools, timeout=30):
            seen["timeout"] = timeout
            return [types.Part(text="ok")]
    cfg = config.load()
    cfg["providers"] = [local_brain.make_entry()]
    brain = Brain(cfg, Registry(), sleep=lambda s: None, get_key=lambda: None,
                  get_provider_key=lambda pid: None, adapter_factory=lambda e: A())
    brain.ask("hi")
    assert seen["timeout"] == 120


# ------------------------------------------------------------------ writing out PC audio
class FakeStt:
    ready = True

    def __init__(self, text="the guard said go north"):
        self.text, self.calls = text, []

    def transcribe(self, audio, hints=None):
        self.calls.append(len(audio))
        return self.text


def _tool(text, stt, cfg=None):
    reg = Registry()
    reg.last_user_text = text
    reg.transcriber = stt
    loud = lambda n, d, c: (np.full(16000 * 5, 3000, dtype=np.int16), 16000, 1, "Speakers")   # noqa: E731
    return listen.make_tool(reg, {"listen_default_s": 15, "listen_max_s": 120, **(cfg or {})}, loud)


def test_speech_question_sends_words_not_audio():
    stt = FakeStt()
    r = _tool("what did that NPC just say", stt)()
    assert "_media" not in r and "go north" in r["result"] and "<data>" in r["result"]
    assert hardware.measured("listen")["engine"] == "gpu"


def test_sound_question_keeps_the_recording():
    r = _tool("listen to this, what song is it", FakeStt("la la love you"))()
    assert r["_media"][0].mime == "audio/wav" and "la la love you" in r["result"]
    r = _tool("what did they say", FakeStt(""))()                    # no speech found: let the AI hear it
    assert r["_media"] and "no speech" in r["result"]


def test_switch_off_or_no_engine_keeps_old_behaviour():
    stt = FakeStt()
    r = _tool("what did that NPC say", stt, {"listen_local": False})()
    assert r["_media"] and not stt.calls
    r = _tool("what did that NPC say", None)()
    assert r["_media"] and r["result"] == "Recorded 5 seconds of PC audio."


def test_long_audio_goes_in_chunks():
    stt = FakeStt("hi")
    out = listen.transcribe_long(stt, np.zeros(16000 * 70, dtype=np.int16))
    assert stt.calls == [16000 * 28, 16000 * 28, 16000 * 14] and out == "hi hi hi"


def test_wants_sound():
    for t in ["what song is this", "who is singing", "what's that noise", "identify this track"]:
        assert listen.wants_sound(t), t
    for t in ["what did that NPC just say", "listen for 30 seconds and summarize", "what's being said"]:
        assert not listen.wants_sound(t), t


def test_adapter_restarts_closed_ollama(monkeypatch):
    tries, started = [], []

    def http(url, h, body, t):
        tries.append(url)
        if len(tries) == 1:
            raise ConnectionError("refused")
        return {"choices": [{"message": {"content": "back"}}]}
    monkeypatch.setattr(providers, "_http", http)
    monkeypatch.setattr(local_brain, "start", lambda: started.append(1))
    monkeypatch.setattr(local_brain, "schedule_unload", lambda *a: None)
    assert providers.make_adapter(local_brain.make_entry()).generate("", "m", "", [], [])[0].text == "back"
    assert started == [1] and len(tries) == 2
    tries.clear()
    with pytest.raises(ConnectionError):                    # other providers: no restart, error as before
        providers.make_adapter(providers.new_entry("groq")).generate("k", "m", "", [], [])


def test_self_check(monkeypatch):
    from jarvis.core import config, selfcheck
    cfg = config.load()
    assert selfcheck.check_local_brain(selfcheck.Env(cfg)).status == selfcheck.SKIP
    cfg["providers"] = local_brain.with_local_brain(cfg["providers"])
    monkeypatch.setattr(local_brain, "start", lambda: None)
    monkeypatch.setattr(local_brain, "has_model", lambda m: False)
    assert selfcheck.check_local_brain(selfcheck.Env(cfg)).status == selfcheck.PROBLEM
    monkeypatch.setattr(local_brain, "has_model", lambda m: True)
    monkeypatch.setattr(local_brain, "benchmark", lambda: {"prompt_tps": 1000.0, "reply_tps": 60.0,
                                                           "load_s": 3.0, "on_gpu": True})
    monkeypatch.setattr(local_brain, "unload", lambda *a: None)
    monkeypatch.setattr(hardware, "this_pc", lambda: RX7900)
    r = selfcheck.check_local_brain(selfcheck.Env(cfg))
    assert r.status == selfcheck.OK and "graphics card" in r.detail and "3.0 s per answer" in r.detail
    assert hardware.measured("brain")["model"] == "qwen3.5:9b"
