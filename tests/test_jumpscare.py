"""Jumpscares: picture/sound prep on the sender and the safety checks on the receiver (all offline)."""
import io
import struct
import wave
import zlib
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from jarvis.pc import jumpscare as js


def _png(img) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _wav(pcm, rate=24000, channels=1, width=2) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


# ---------- sender ----------
def test_prepare_big_jpeg_shrinks(tmp_path):
    p = tmp_path / "big.jpg"
    Image.new("RGB", (4000, 3000), (200, 30, 30)).save(p)
    data = js.prepare_image(p)
    assert data.startswith(b"\x89PNG")
    assert js.read_image(data).size == (1600, 1200)


def test_prepare_keeps_transparency(tmp_path):
    img = Image.new("RGBA", (300, 200), (255, 0, 0, 255))
    img.putpixel((0, 0), (0, 0, 0, 0))
    img.putpixel((5, 5), (0, 255, 0, 128))
    p = tmp_path / "ghost.png"
    img.save(p)
    back = js.read_image(js.prepare_image(p))
    assert back.getpixel((0, 0))[3] == 0 and back.getpixel((5, 5))[3] == 128 and back.getpixel((100, 100))[3] == 255


def test_palette_png_with_transparency_keeps_alpha(tmp_path):
    img = Image.new("P", (50, 50), 1)
    img.putpalette([0, 0, 0, 255, 255, 255] + [0] * 762)
    img.info["transparency"] = 0
    img.putpixel((3, 3), 0)
    p = tmp_path / "pal.png"
    img.save(p, transparency=0)
    back = js.read_image(js.prepare_image(p))
    assert back.getpixel((3, 3))[3] == 0 and back.getpixel((20, 20))[3] == 255


def test_prepare_noise_image_fits_the_limit(tmp_path):
    rng = np.random.default_rng(1)
    p = tmp_path / "noise.png"
    Image.fromarray(rng.integers(0, 256, (1600, 1600, 4), dtype=np.uint8), "RGBA").save(p)
    data = js.prepare_image(p)
    assert len(data) <= js.IMAGE_MAX_BYTES
    assert max(js.read_image(data).size) <= 1600


def test_prepare_animated_gif_uses_first_frame(tmp_path):
    p = tmp_path / "a.gif"
    frames = [Image.new("RGB", (40, 40), c) for c in ((255, 0, 0), (0, 0, 255))]
    frames[0].save(p, save_all=True, append_images=frames[1:])
    assert js.read_image(js.prepare_image(p)).getpixel((5, 5))[:3] == (255, 0, 0)


def test_prepare_sound_mixes_resamples_and_cuts(tmp_path):
    t = np.arange(44100 * 8) / 44100
    tone = (np.sin(2 * np.pi * 440 * t) * 20000).astype(np.int16)
    stereo = np.stack([tone, tone], axis=1)
    p = tmp_path / "long.wav"
    p.write_bytes(_wav(stereo, rate=44100, channels=2))
    pcm = js.read_sound(js.prepare_sound(p))
    assert len(pcm) == 24000 * 5 and pcm.dtype == np.int16 and np.abs(pcm).max() > 15000


# ---------- receiver ----------
def _apng() -> bytes:
    buf = io.BytesIO()
    frames = [Image.new("RGBA", (20, 20), c) for c in ((255, 0, 0, 255), (0, 255, 0, 255))]
    frames[0].save(buf, "PNG", save_all=True, append_images=frames[1:])
    return buf.getvalue()


def _bomb_png() -> bytes:
    """Header says 1600x1600 but the compressed data inflates to ~50 MB."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    ihdr = struct.pack(">IIBBBBB", 1600, 1600, 8, 6, 0, 0, 0)
    idat = zlib.compress(b"\x00" * (50 * 1024 * 1024), 9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _huge_header_png() -> bytes:
    good = _png(Image.new("RGBA", (10, 10)))
    ihdr = struct.pack(">IIBBBBB", 60000, 60000, 8, 6, 0, 0, 0)
    head = struct.pack(">I", 13) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))
    return good[:8] + head + good[33:]


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (10, 10)).save(buf, "JPEG")
    return buf.getvalue()


@pytest.mark.parametrize("make", [
    _jpeg,
    lambda: _png(Image.new("RGBA", (1601, 10))),
    _huge_header_png,
    _apng,
    lambda: _png(Image.new("RGBA", (300, 300), (1, 2, 3, 255)))[:200],
    lambda: b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 10,
    lambda: b"not a picture at all",
    lambda: b"",
])
def test_read_image_refuses(make):
    with pytest.raises(js.BadMedia):
        js.read_image(make())


def test_read_image_bomb_never_crashes_or_grows():
    try:
        img = js.read_image(_bomb_png())
    except js.BadMedia:
        return
    assert img.size == (1600, 1600)            # decoded only what the size allows, extra data ignored


@pytest.mark.parametrize("data", [
    _wav(np.zeros((2400, 2), np.int16), channels=2),
    _wav(np.zeros(2400, np.uint8), width=1),
    _wav(np.zeros(2400, np.int16), rate=44100),
    _wav(np.zeros(24000 * 6, np.int16)),
    _wav(np.zeros(0, np.int16)),
    b"RIFF....WAVEjunk",
    b"not a sound",
])
def test_read_sound_refuses(data):
    with pytest.raises(js.BadMedia):
        js.read_sound(data)


def test_read_sound_ok():
    pcm = (np.arange(2400) % 200 - 100).astype(np.int16)
    assert np.array_equal(js.read_sound(_wav(pcm)), pcm)


@pytest.mark.parametrize("sent,cap,want", [
    ("fit", "medium", "medium"), ("small", "fit", "small"), ("fit", "fit", "fit"),
    ("medium", "small", "small"), ("huge", "fit", "medium"), ("fit", "", "medium"),
])
def test_effective_size(sent, cap, want):
    assert js.effective_size(sent, cap) == want


def test_limit_volume():
    pcm = np.array([32767, -32768, 1000], np.int16)
    assert js.limit_volume(pcm, 50).tolist() == [16383, -16384, 500]
    assert not js.limit_volume(pcm, 0).any()
    assert js.limit_volume(pcm, 100).tolist() == pcm.tolist()


# ---------- receive + send over a real link (two Link objects on 127.0.0.1) ----------
from tests.test_link import _make, _pair  # noqa: E402
from jarvis.core.registry import Registry  # noqa: E402


@pytest.fixture
def scare(tmp_path, monkeypatch):
    """a = the pranked PC (receiver), b = the sender. Returns (a, b, events, sounds, clock, files)."""
    import jarvis.core.link as core_link
    a, b = _make(tmp_path, "Gaming"), _make(tmp_path, "Laptop")
    _pair(a, b)
    events, sounds, clock = [], [], [1000.0]
    reg = Registry()
    reg.ui_event = lambda name, data: events.append((name, data))
    reg.play_sound = sounds.append
    reg.is_muted = lambda: False
    ready, handle = js.make_handler(reg, clock=lambda: clock[0])
    a.on("jumpscare", "jumpscare", handle, parts={"image": js.IMAGE_MAX_BYTES, "sound": js.SOUND_MAX_BYTES},
         ready=ready)
    monkeypatch.setattr(core_link, "link", b)
    img = Image.new("RGBA", (400, 300), (255, 0, 0, 255))
    img.putpixel((0, 0), (0, 0, 0, 0))
    (tmp_path / "face.png").write_bytes(_png(img))
    (tmp_path / "scream.wav").write_bytes(_wav(np.full(2400, 20000, np.int16)))
    files = SimpleNamespace(img=tmp_path / "face.png", snd=tmp_path / "scream.wav")
    yield a, b, events, sounds, clock, files, reg
    a.stop()
    b.stop()



def _allow(a, on=True):
    a.store.set_permission(a.store.all()[0].device_id, "jumpscare", on)
    return a.store.all()[0].device_id


def _bid(b):
    return b.store.all()[0].device_id


def test_scare_off_by_default(scare):
    a, b, events, sounds, clock, f, _ = scare
    msg = js.send_jumpscare(_bid(b), f.img, None, "fit", 30)
    assert "doesn't allow" in msg and events == []


def test_scare_end_to_end_with_receiver_limits(scare):
    a, b, events, sounds, clock, f, _ = scare
    _allow(a)
    assert js.send_jumpscare(_bid(b), f.img, f.snd, "fit", 30) == "Sent to Gaming."
    (name, data), = events
    assert name == "jumpscare" and data["size"] == "medium" and data["see_through"] == 30   # capped by receiver
    assert data["image"].mode == "RGBA" and data["image"].getpixel((0, 0))[3] == 0          # transparency kept
    assert len(sounds) == 1 and int(np.abs(sounds[0]).max()) == 20000 * 40 // 100        # volume limit 40 %


def test_scare_volume_zero_plays_nothing(scare):
    a, b, events, sounds, clock, f, _ = scare
    pid = _allow(a)
    a.store.set_scare_limits(pid, max_size="fit", volume=0)
    assert js.send_jumpscare(_bid(b), f.img, f.snd, "fit", 80).startswith("Sent")
    assert events[0][1]["size"] == "fit" and sounds == []


def test_scare_cooldown(scare):
    a, b, events, sounds, clock, f, _ = scare
    _allow(a)
    assert js.send_jumpscare(_bid(b), f.img, None, "small", 0).startswith("Sent")
    clock[0] += 10
    assert "Wait" in js.send_jumpscare(_bid(b), f.img, None, "small", 0)
    clock[0] += 21
    assert js.send_jumpscare(_bid(b), f.img, None, "small", 0).startswith("Sent")
    assert len(events) == 2


def test_scare_muted_refused(scare):
    a, b, events, sounds, clock, f, reg = scare
    _allow(a)
    reg.is_muted = lambda: True
    assert "muted" in js.send_jumpscare(_bid(b), f.img, None, "small", 0)
    assert events == []


def test_bad_sound_still_shows_picture(scare):
    a, b, events, sounds, clock, f, _ = scare
    _allow(a)
    ready, handle = js.make_handler(SimpleNamespace(is_muted=lambda: False, ui_event=lambda *x: events.append(x),
                                                    play_sound=sounds.append))
    peer = a.store.all()[0]
    rt, _ = handle(peer, {"size": "small", "see_through": 10},
                   {"image": _png(Image.new("RGBA", (10, 10))), "sound": b"not a sound"})
    assert rt == "ok" and len(events) == 1 and sounds == []
    rt, rb = handle(peer, {"size": "small", "see_through": 10}, {"image": b"junk"})
    assert rt == "error"


def test_send_jumpscare_plain_errors(scare, tmp_path):
    a, b, events, sounds, clock, f, _ = scare
    _allow(a)
    assert js.send_jumpscare(_bid(b), None, None, "fit", 30) == "Choose a picture first."
    (tmp_path / "x.png").write_text("nope")
    assert "couldn't open that picture" in js.send_jumpscare(_bid(b), tmp_path / "x.png", None, "fit", 30)
    assert "couldn't open that sound" in js.send_jumpscare(_bid(b), f.img, tmp_path / "x.png", "fit", 30)
    assert events == []


def test_preview_shows_here(scare):
    a, b, events, sounds, clock, f, reg = scare
    msg = js.make_preview(reg)(f.img, f.snd, "fit", 30)
    assert "Esc" in msg and events[0][1]["size"] == "fit" and len(sounds) == 1
