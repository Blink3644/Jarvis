"""Jumpscares: picture/sound prep on the sender and the safety checks on the receiver (all offline)."""
import io
import struct
import wave
import zlib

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
