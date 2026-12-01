"""Looks for the settings window that match the on-screen pop-up looks (looks.py).

"standard" is the normal Jarvis look (style.py's own colours) and the default. Every other theme is:
  - a palette that style.use_palette() swaps in before the window is built,
  - small touches on each settings box (DECOR: heading style, corner brackets, a wave line, a border),
  - a badge at the top of the sidebar in place of the "JARVIS" name, drawn from the matching pop-up.

Everything is drawn with Pillow at several times the size and shrunk, so edges are smooth (no jagged
pixels). The theme is picked once, when the settings window opens.
"""
import logging
import math
import time

from . import style

log = logging.getLogger(__name__)

LABELS = {"standard": "Jarvis (standard)", "hud": "Arc Reactor", "glass": "Holo Glass", "tactical": "Tactical",
          "waveform": "Waveform", "orbit": "Orbit", "neon": "Neon", "minimal": "Minimal"}
MONO = "Consolas"
UI = "Segoe UI"


def _pal(win, side, card, inner, field, border, menu, menubtn, text, muted, sel, hover, btn, btn_hover, acc):
    return {"WINDOW_BG": win, "SIDEBAR_BG": side, "CARD_BG": card, "INNER_BG": inner, "FIELD_BG": field,
            "FIELD_BORDER": border, "MENU_BG": menu, "MENU_BUTTON": menubtn, "TEXT": text, "MUTED": muted,
            "SELECTED_BG": sel, "HOVER_BG": hover, "ACCENT": btn, "ACCENT_HOVER": btn_hover, "ACCENT_TEXT": acc}


# key: (palette, text on accent buttons, corner radius, font family or None, box border colour or None)
THEMES = {
    "hud": (_pal("#04121c", "#061a26", "#0a2230", "#0e2b3b", "#04121c", "#1d4f63", "#0e2b3b", "#12384a",
                 "#dff7ff", "#6fa3b8", "#0f3447", "#0c2a38", "#1a8cba", "#14739a", "#35d8ff"),
            "#ffffff", 4, None, "#12384a"),
    "glass": (_pal("#06151f", "#0a2231", "#0f3247", "#17506b", "#0a2231", "#4fb0d0", "#17506b", "#1d6282",
                   "#ffffff", "#86bccd", "#17506b", "#134560", "#2aa6d1", "#1e87ad", "#7fe3fb"),
              "#ffffff", 16, None, "#2d7c9c"),
    "tactical": (_pal("#05121a", "#05121a", "#081a24", "#0a1d28", "#05121a", "#12384a", "#0a1d28", "#12384a",
                      "#d6f6ff", "#5fa6bf", "#0c2a38", "#0a2230", "#35d8ff", "#22b8dd", "#35d8ff"),
                 "#03141c", 0, MONO, "#1d4f63"),
    "waveform": (_pal("#08161f", "#0c2330", "#0c2330", "#11303f", "#08161f", "#1d4558", "#11303f", "#1d4558",
                      "#e4f6ff", "#7aa6b8", "#133a4a", "#0f2e3c", "#1fa88a", "#178a71", "#3cebaa"),
                 "#ffffff", 14, None, None),
    "orbit": (_pal("#061520", "#081a24", "#0b2230", "#102c3c", "#061520", "#2c6a82", "#102c3c", "#1d4f63",
                   "#dff7ff", "#7aa6b8", "#123445", "#0e2a38", "#1a8cba", "#14739a", "#35d8ff"),
              "#ffffff", 22, None, "#163545"),
    "neon": (_pal("#07050d", "#0e0818", "#130b1f", "#1d1030", "#0b0714", "#6a2a6a", "#1d1030", "#2c1745",
                  "#f5eaff", "#b08fc4", "#2a1440", "#1f0f30", "#d42aa6", "#b01f8a", "#ff6fd8"),
             "#ffffff", 10, None, "#ff3cc8"),
    "minimal": (_pal("#1b1b1d", "#1b1b1d", "#1b1b1d", "#232326", "#232326", "#232326", "#232326", "#232326",
                     "#e6e6e6", "#8a8a8e", "#1b1b1d", "#232326", "#e6e6e6", "#cfcfcf", "#e6e6e6"),
                "#1b1b1d", 6, None, None),
}

# How each theme dresses the settings boxes.
DECOR = {"hud": dict(prefix="◢  ", upper=True, brackets=True), "glass": dict(pill=True),
         "tactical": dict(bar=True, prefix="// ", upper=True), "waveform": dict(wave=True, upper=True),
         "orbit": dict(prefix="◉  ", upper=True), "neon": dict(prefix="✦  ", upper=True),
         "minimal": dict(flat=True)}

BADGE_W = 176                                   # sidebar badge width (logical pixels)


def normalize(key) -> str:
    return key if key in LABELS else "standard"


def apply(key) -> str:
    """Swap in the colours for theme `key` (before the window is built). Returns the key actually used."""
    key = normalize(key)
    if key == "standard":
        style.use_palette(None)
    else:
        pal, btn_text, radius, family, _border = THEMES[key]
        style.use_palette(pal, button_text=btn_text, radius=radius, font_family=family)
    return key


# ---- the settings boxes ----
def decorate_section(sw, key, card, head, title):
    """Dress one settings box (made by SettingsWindow._section) for theme `key`."""
    if key not in DECOR:
        return
    ctk, d, acc = sw.ctk, DECOR[key], style.ACCENT_TEXT[1]
    text = d.get("prefix", "") + (title.upper() if d.get("upper") else title)
    if d.get("bar"):
        head.configure(text="  " + text, fg_color=acc, text_color="#03141c", corner_radius=0)
        head.pack_configure(padx=1, pady=(1, 6), ipadx=8)
    elif d.get("pill"):
        head.configure(text="  " + title + "  ", fg_color="#17506b", corner_radius=10, text_color="#e8fbff",
                       font=style.font(ctk, 12, bold=True))
        head.pack_configure(fill=None, anchor="w", padx=14)
    elif d.get("flat"):
        card.configure(fg_color=style.WINDOW_BG, corner_radius=0)
        head.configure(text=title, text_color=style.MUTED, font=style.font(ctk, 12))
    else:
        head.configure(text=text, text_color="#3cebaa" if d.get("wave") else acc)
    border = THEMES[key][4]
    if border:
        card.configure(border_width=2 if key in ("neon", "glass") else 1, border_color=border)
    if d.get("wave"):
        _wave_line(card)
    if d.get("brackets"):
        for rx, ry, anchor in ((0, 0, "nw"), (1, 0, "ne"), (0, 1, "sw"), (1, 1, "se")):
            for wd, ht in ((12, 2), (2, 12)):
                ctk.CTkFrame(card, width=wd, height=ht, fg_color=acc, corner_radius=0).place(
                    relx=rx, rely=ry, anchor=anchor)


def wave_bars(width, n_step=5):
    """The still, segmented wave under Waveform boxes: [(x, height, colour)], louder in the middle."""
    n = int(width // n_step)
    out = []
    for k in range(n):
        x = k * n_step + n_step / 2
        env = 0.2 + 0.8 * math.exp(-((x / width - 0.5) ** 2) / 0.05)
        v = env * (0.45 + 0.55 * abs(math.sin(k * 1.3) * math.cos(k * 0.37 + 1.3)))
        out.append((x, 2 + 6 * v, mix("#35d8ff", "#3cebaa", k / max(1, n - 1))))
    return out


def _wave_line(card):
    import tkinter as tk
    bg = style.CARD_BG[1]
    line = tk.Canvas(card, height=10, bg=bg, highlightthickness=0)
    line.pack(side="bottom", fill="x", padx=16, pady=(0, 10))

    def paint(e):
        try:
            from PIL import Image, ImageDraw, ImageTk
            S, w, h = 4, max(e.width, 2), 10
            im = Image.new("RGB", (w * S, h * S), bg)
            dr = ImageDraw.Draw(im)
            for x, hh, col in wave_bars(w):
                dr.rounded_rectangle([(x - 1) * S, (h / 2 - hh / 2) * S, (x + 1) * S, (h / 2 + hh / 2) * S],
                                     radius=S, fill=col)
            line._img = ImageTk.PhotoImage(im.resize((w, h), Image.LANCZOS))
            line.delete("all")
            line.create_image(0, 0, image=line._img, anchor="nw")
        except Exception:
            log.debug("wave line", exc_info=True)
    line.bind("<Configure>", paint)


# ---- the sidebar badge ----
def sidebar_badge(sw, key, side):
    """Put the theme's badge at the top of the sidebar. Returns the label, or None (standard look)."""
    if key not in THEMES:
        return None
    ctk = sw.ctk
    try:
        if key == "minimal":                     # just the pop-up's little blue orb and the name
            img = orb_image(12, "#8ab4f8", scale=2)
            lab = ctk.CTkLabel(side, text="  Jarvis", anchor="w", compound="left", text_color=style.TEXT,
                               font=style.font(ctk, 15),
                               image=ctk.CTkImage(dark_image=img, light_image=img, size=(12, 12)))
            lab.pack(fill="x", padx=16, pady=(16, 12))
            return lab
        img = badge_image(key, style.SIDEBAR_BG[1], scale=2)
        size = (BADGE_W, round(img.height * BADGE_W / img.width))
        lab = ctk.CTkLabel(side, text="", image=ctk.CTkImage(dark_image=img, light_image=img, size=size))
        lab.pack(padx=12, pady=(12, 8))
        return lab
    except Exception:                            # no Pillow / font trouble: fall back to the plain name
        log.exception("could not draw the %s badge", key)
        return None


def orb_image(size, colour, scale=2):
    from PIL import Image, ImageDraw
    S = 8
    im = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse([S, S, (size - 1) * S, (size - 1) * S], fill=colour)
    return im.resize((size * scale, size * scale), Image.LANCZOS)


def badge_image(key, bg, scale=2):
    """The badge as a Pillow image, BADGE_W * scale wide."""
    from PIL import Image
    if key in ("glass", "neon"):                 # these two come straight from the pop-up's drawing code
        from .looks import LOOKS
        look = LOOKS[key]()
        look.width = 250
        look.render(dict(state="idle", user="", body="Settings", body_dim=False, word="", move=False),
                    k=scale * BADGE_W / look.width)
        if key == "glass":                       # the orb only, no voice bars
            boxes = look.sprite_boxes
            look.sprite_boxes = lambda: boxes()[:1]
        else:                                    # the ring centred in the shorter badge
            look.CY = look.h / 2
        im = look.compose(0.3, 0.7)
        out = Image.new("RGBA", im.size, bg)
        out.alpha_composite(im)
        return out.convert("RGB")
    return render_emblem(key, BADGE_W, bg, scale=scale)


def mix(a, b, t):
    a, b = a.lstrip("#"), b.lstrip("#")
    ca = [int(a[i:i + 2], 16) for i in (0, 2, 4)]
    cb = [int(b[i:i + 2], 16) for i in (0, 2, 4)]
    return "#%02x%02x%02x" % tuple(int(ca[i] + (cb[i] - ca[i]) * t) for i in range(3))


def _hex(cx, cy, r):
    pts = []
    for k in range(6):
        t = math.radians(60 * k + 30)
        pts += [cx + r * math.cos(t), cy + r * math.sin(t)]
    return pts


def draw_emblem(c, key, w, bg):
    """Draw the badge for `key` with canvas-style calls on c (w wide). Returns the height used."""
    acc = "#35d8ff"
    if key == "hud":                                  # Arc Reactor: reactor + J.A.R.V.I.S
        h, cx, cy, R = 64, 32, 32, 20
        for (x0, y0, sx, sy) in ((1, 1, 1, 1), (w - 2, 1, -1, 1), (1, h - 2, 1, -1), (w - 2, h - 2, -1, -1)):
            c.line(x0, y0 + sy * 10, x0, y0, x0 + sx * 10, y0, fill=acc, width=2)
        c.oval(cx - R - 2, cy - R - 2, cx + R + 2, cy + R + 2, fill=mix(acc, bg, 0.86))
        c.oval(cx - R + 7, cy - R + 7, cx + R - 7, cy + R - 7, fill=mix(acc, bg, 0.7))
        for i in range(36):
            t = math.radians(i * 10)
            ln = 4 if i % 3 == 0 else 2
            c.line(cx + (R + 3) * math.cos(t), cy + (R + 3) * math.sin(t),
                   cx + (R + 3 + ln) * math.cos(t), cy + (R + 3 + ln) * math.sin(t), fill=acc)
        for s in (20, 140, 260):
            c.arc(cx - R, cy - R, cx + R, cy + R, s, 80, acc, 2)
        r = R - 6
        for s in (80, 200, 320):
            c.arc(cx - r, cy - r, cx + r, cy + r, s, 60, acc, 1)
        c.oval(cx - 6, cy - 6, cx + 6, cy + 6, fill="#c8f4ff")
        c.oval(cx - 3, cy - 3, cx + 3, cy + 3, fill="#ffffff")
        c.text(66, 22, "J.A.R.V.I.S", acc, (UI, 11, True))
        c.line(66, 36, w - 12, 36, fill="#1d4f63")
        c.text(66, 46, "SETTINGS", "#6fa3b8", (UI, 7, True))
        return h
    if key == "tactical":                             # Tactical: the cyan header bar and the hexagon
        h, K, B = 74, 10, 22
        c.rect(0, 0, w, B, fill=acc)
        c.polygon((0, 0, K, 0, 0, K), fill=bg)
        c.text(K + 4, B // 2, "JARVIS // CFG", "#03141c", (MONO, 9, True))
        c.text(w - 6, B // 2, time.strftime("%H:%M"), "#03141c", (MONO, 9, True), anchor="rm")
        for x in range(12, w, 12):
            c.line(x, B, x, h, fill="#0a1d28")
        for y in range(B + 12, h, 12):
            c.line(0, y, w, y, fill="#0a1d28")
        cx, cy = 26, B + 26
        c.polygon(_hex(cx, cy, 18), outline=acc, width=2)
        c.polygon(_hex(cx, cy, 10), fill=acc)
        c.text(54, cy - 7, "> SYSTEM CONFIG", "#d6f6ff", (MONO, 8, False))
        for i in range(10):
            c.rect(54 + i * 7, cy + 5, 58 + i * 7, cy + 9, fill=acc if i < 6 else "#12384a")
        return h
    if key == "waveform":                             # Waveform: the band of bars, cyan to green
        h, n = 62, 24
        bw = (w - 8) / n
        for i in range(n):
            shape = 1 - abs(i - n / 2) / (n / 1.5)
            v = (0.35 + 0.65 * abs(math.sin(i * 1.3) * math.cos(i * 0.45))) * shape
            hh = 3 + 22 * v
            x = 4 + i * bw + bw / 2
            c.line(x, 16 - hh / 2, x, 16 + hh / 2, fill=mix(acc, "#3cebaa", i / n),
                   width=max(2, int(bw * 0.55)), round_caps=True)
        c.text(6, 44, "JARVIS", "#3cebaa", (UI, 12, True))
        c.text(80, 45, "·  settings", "#7aa6b8", (UI, 9, False))
        return h
    # Orbit: the ring with its arcs and two moons
    h, cx, cy, R = 70, 34, 35, 30
    c.oval(cx - R - 1, cy - R - 1, cx + R + 1, cy + R + 1, fill=mix(acc, bg, 0.75))
    c.oval(cx - R + 2, cy - R + 2, cx + R - 2, cy + R - 2, fill="#061520", outline="#1d4f63")
    for k in range(32):
        t = math.radians(k * 11.25)
        r1, r2 = R - 3, R - (6 if k % 4 == 0 else 5)
        c.line(cx + r1 * math.cos(t), cy + r1 * math.sin(t), cx + r2 * math.cos(t), cy + r2 * math.sin(t),
               fill="#1d4f63")
    for s in (10, 100, 190, 280):
        r = R - 8
        c.arc(cx - r, cy - r, cx + r, cy + r, s, 56, acc, 2)
    for s in (50, 170, 290):
        r = R - 13
        c.arc(cx - r, cy - r, cx + r, cy + r, s, 70, acc, 1)
    c.oval(cx - 9, cy - 9, cx + 9, cy + 9, fill=mix(acc, "#061520", 0.55))
    c.oval(cx - 5, cy - 5, cx + 5, cy + 5, fill="#bff3ff")
    for t in (-60, 120):
        a = math.radians(t)
        x, y = cx + (R - 1) * math.cos(a), cy + (R - 1) * math.sin(a)
        c.oval(x - 3, y - 3, x + 3, y + 3, fill=acc)
    c.text(76, 28, "JARVIS", acc, (UI, 12, True))
    c.text(76, 46, "settings", "#7aa6b8", (UI, 9, False))
    return h


_FONTS = {(UI, False): ("segoeui.ttf", "DejaVuSans.ttf"), (UI, True): ("segoeuib.ttf", "DejaVuSans-Bold.ttf"),
          (MONO, False): ("consola.ttf", "DejaVuSansMono.ttf"),
          (MONO, True): ("consolab.ttf", "DejaVuSansMono-Bold.ttf")}


class _Pen:
    """Draws on a Pillow image at S times the size (shrunk afterwards, which smooths every edge)."""

    def __init__(self, w, h, bg, S):
        from PIL import Image, ImageDraw
        self.S = S
        self.img = Image.new("RGB", (w * S, h * S), bg)
        self.d = ImageDraw.Draw(self.img)

    def _p(self, pts):
        return [v * self.S for v in pts]

    def _w(self, width):
        return max(1, round(width * self.S))

    def line(self, *pts, fill, width=1, round_caps=False):
        p, wd = self._p(pts), self._w(width)
        self.d.line(p, fill=fill, width=wd, joint="curve")
        if round_caps:
            r = wd / 2
            for x, y in ((p[0], p[1]), (p[-2], p[-1])):
                self.d.ellipse([x - r, y - r, x + r, y + r], fill=fill)

    def oval(self, x0, y0, x1, y1, fill=None, outline=None, width=1):
        self.d.ellipse(self._p((x0, y0, x1, y1)), fill=fill, outline=outline, width=self._w(width))

    def rect(self, x0, y0, x1, y1, fill):
        self.d.rectangle(self._p((x0, y0, x1, y1)), fill=fill)

    def polygon(self, pts, fill=None, outline=None, width=1):
        p = self._p(pts)
        if fill:
            self.d.polygon(p, fill=fill)
        if outline:
            self.d.line(list(p) + list(p[:2]), fill=outline, width=self._w(width), joint="curve")

    def arc(self, x0, y0, x1, y1, start, extent, colour, width):
        # start/extent counter-clockwise from 3 o'clock (like Tk); Pillow goes clockwise
        self.d.arc(self._p((x0, y0, x1, y1)), start=-(start + extent), end=-start, fill=colour,
                   width=self._w(width))

    def text(self, x, y, text, fill, font, anchor="lm"):
        self.d.text((x * self.S, y * self.S), text, fill=fill, font=self._font(font), anchor=anchor)

    def _font(self, spec):
        from PIL import ImageFont
        fam, size, bold = spec
        px = round(size * 96 / 72 * self.S)
        for name in _FONTS[(fam, bold)]:
            for path in (name, "/usr/share/fonts/truetype/dejavu/" + name):
                try:
                    return ImageFont.truetype(path, px)
                except OSError:
                    pass
        return ImageFont.load_default()


def render_emblem(key, w, bg, scale=1, S=8):
    """A drawn badge as a smooth Pillow image, w * scale pixels wide."""
    from PIL import Image
    pen = _Pen(w, 100, bg, S)
    h = draw_emblem(pen, key, w, bg)
    return pen.img.crop((0, 0, w * S, h * S)).resize((w * scale, h * scale), Image.LANCZOS)
