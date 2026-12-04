"""Jarvis's own voice volume: one setting (0-100 %), used by the speaker, the voice tools and the slider."""
import numpy as np
import pytest

from jarvis.core import config
from jarvis.core.registry import Registry
from jarvis.core.voice import speaker as sp
from jarvis.core.voice import volume
from jarvis.pc import media


def test_default_is_full_volume():
    assert config.DEFAULTS["voice_volume"] == 100


@pytest.mark.parametrize("raw, want", [(50, 50), ("60", 60), (40.6, 41), (150, 100), (-5, 0),
                                       (None, 100), ("loud", 100), (True, 100)])
def test_clamp(raw, want):
    assert volume.clamp(raw) == want


def test_gain_curve():
    assert volume.gain(100) == 1.0 and volume.gain(0) == 0.0
    steps = [volume.gain(p) for p in range(0, 101, 10)]
    assert steps == sorted(steps) and len(set(steps)) == len(steps)      # always louder as the slider goes up
    assert 0.15 < volume.gain(50) < 0.35          # loudness, not raw amplitude: half-way sounds about half as loud


def test_scale():
    pcm = np.array([1000, -32768, 32767, 0], dtype=np.int16)
    assert volume.scale(pcm, 100) is pcm                  # full volume: untouched, no copy
    half = volume.scale(pcm, 50)
    big = pcm.astype(np.int32)
    assert half.dtype == np.int16 and np.all(np.abs(half.astype(np.int32)) <= np.abs(big)) and half[1] == -8192
    assert not volume.scale(pcm, 0).any()


@pytest.fixture
def spk(monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(sp.threading, "Thread", lambda *a, **k: type("T", (), {"start": lambda s: None})())
        return sp.Speaker({"tts_voice": "en-GB-RyanNeural", "voice_volume": 100})


def test_speaker_follows_the_setting_while_playing(spk):
    pcm = np.full(10, 20000, dtype=np.int16)
    assert spk.loudness(pcm)[0] == 20000
    spk.cfg["voice_volume"] = 30                   # the slider or a voice command changes the shared cfg
    assert 0 < spk.loudness(pcm)[0] < 20000 * 0.2
    spk.cfg.pop("voice_volume")                    # old config without the key: full volume
    assert spk.loudness(pcm)[0] == 20000


@pytest.fixture
def saved(monkeypatch):
    out = []
    monkeypatch.setattr(media.config, "save", lambda cfg: out.append(dict(cfg)))
    return out


def test_voice_tools_change_and_save(saved):
    cfg = {"voice_volume": 70}
    assert media.set_jarvis_volume(cfg, 40) == {"jarvis_voice_volume": 40}
    assert cfg["voice_volume"] == 40 and saved[-1]["voice_volume"] == 40
    assert media.change_jarvis_volume(cfg, 15)["jarvis_voice_volume"] == 55
    assert media.change_jarvis_volume(cfg, 500)["jarvis_voice_volume"] == 100
    assert media.change_jarvis_volume(cfg, -500)["jarvis_voice_volume"] == 0
    assert media.change_jarvis_volume(cfg)["jarvis_voice_volume"] == media.JARVIS_STEP     # "louder" alone
    assert media.get_jarvis_volume(cfg) == {"jarvis_voice_volume": media.JARVIS_STEP}
    assert len(saved) == 5                                  # reading doesn't save


def test_voice_tools_are_registered_and_kept_apart_from_pc_volume():
    reg = Registry()
    media.register(reg, {"voice_volume": 100})
    for n in ("get_jarvis_volume", "set_jarvis_volume", "change_jarvis_volume"):
        assert n in reg.tools
        assert "pc volume" in reg.tools[n].description.lower()            # says it is NOT the PC volume
    assert "jarvis" in reg.tools["set_volume"].description.lower()        # and the PC tool points back
    assert reg.tools["get_jarvis_volume"].side_effect is False


@pytest.mark.parametrize("text", ["volume 50%", "speak louder", "talk quieter", "turn your voice down",
                                  "speak up", "can you be quieter"])
def test_volume_words_send_both_volume_tools(text):
    reg = Registry()
    media.register(reg, {})
    for t in media.TOPICS:
        reg.add_topic(*t)
    reg.begin_turn(text)
    got = {d["name"] for d in reg.declarations(for_turn=True)}
    assert {"set_jarvis_volume", "change_jarvis_volume"} <= got, text
