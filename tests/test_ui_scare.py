"""The jumpscare pop-up: where it goes, how big, and that it's drawn smooth and see-through (no Tk needed)."""
from PIL import Image

from jarvis.core.ui import scare

SCREEN = (0, 0, 1920, 1080)


def test_scare_rect_sizes():
    x, y, w, h = scare.scare_rect(1600, 900, SCREEN, "small")
    assert h <= 162 and x + w == 1920 - 24 and y == 24 and abs(w / h - 16 / 9) < 0.02
    x, y, w, h = scare.scare_rect(1600, 900, SCREEN, "medium")
    assert w <= 768 and h <= 432 and abs((x + w / 2) - 960) <= 1 and abs((y + h / 2) - 540) <= 1
    x, y, w, h = scare.scare_rect(1600, 900, SCREEN, "fit")
    assert h == 1080 - 48 and w <= 1872 and abs((x + w / 2) - 960) <= 1


def test_fit_tall_picture_uses_full_height():
    x, y, w, h = scare.scare_rect(500, 1500, SCREEN, "fit")
    assert h == 1080 - 48 and w < h


def test_second_monitor_offsets():
    x, y, w, h = scare.scare_rect(400, 300, (1920, 0, 3840, 1080), "small")
    assert x + w == 3840 - 24


def test_tiny_picture_not_blown_up_over_2x():
    assert scare.scare_rect(50, 50, SCREEN, "fit")[2:] == (100, 100)


def test_render_keeps_transparent_pixels_and_see_through():
    img = Image.new("RGBA", (200, 200), (255, 0, 0, 255))
    img.putpixel((100, 50), (0, 0, 0, 0))
    out = scare.render(img, 200, 200, 30)
    assert out.getpixel((100, 50))[3] == 0
    assert abs(out.getpixel((100, 100))[3] - round(255 * 0.7)) <= 2


def test_render_corners_are_smooth():
    out = scare.render(Image.new("RGBA", (400, 400), (255, 255, 255, 255)), 400, 400, 0)
    a = out.getchannel("A")
    assert a.getpixel((0, 0)) == 0 and a.getpixel((200, 200)) == 255
    edge = [a.getpixel((i, i)) for i in range(0, 16)]
    assert any(0 < v < 255 for v in edge)        # anti-aliased curve, not a hard step


def test_fade_in_hold_fade_out():
    t = [0.0]
    w = scare.ScareWindow(root=None, clock=lambda: t[0])
    w.started = 0.0
    assert abs(w.alpha_at(0.06) - 0.5) < 1e-9 and w.alpha_at(1.0) == 1.0
    w.closing_at = 4.0
    assert abs(w.alpha_at(4.2) - 0.5) < 1e-9 and w.alpha_at(4.5) == 0.0


def test_no_halo_along_transparent_edges():
    """A hard-edged transparent PNG, shrunk and enlarged, must not get a light/dark ring next to its edge."""
    img = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    for x in range(150, 300):
        for y in range(300):
            img.putpixel((x, y), (200, 30, 30, 255))
    for w in (97, 520):
        a = scare.render(img, w, w, 0).getchannel("A")
        row = [a.getpixel((i, w // 2)) for i in range(w)]
        assert row == sorted(row)                        # alpha only rises across the edge: no ringing
