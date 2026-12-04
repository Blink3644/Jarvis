"""The looks of the on-screen panel (Settings > Look > "Look of the on-screen panel").

Every look is painted with Pillow, drawn at twice the size and scaled down, so edges, rings and glows
are smooth (no jagged pixels). A look paints its still parts once per text/state change (render) and
only its moving parts about 30 times a second while Jarvis listens, thinks or speaks (compose).
The result is a transparent RGBA picture; overlay.py puts it on screen (on Windows as a per-pixel
see-through window, so rounded corners and glows blend with whatever is behind). No graphics card.
"""
import functools
import math
import time

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUTSIDE = "#0b0f14"                   # what see-through parts show where per-pixel see-through isn't available
SS = 2                                # supersampling: shapes are drawn this many times bigger, then scaled down
STATE_COLORS = {"idle": "#35d8ff", "listening": "#3cebaa", "thinking": "#ffbe3c", "speaking": "#78dcff",
                "notice": "#ffbe3c"}
WORDS = {"listening": "LISTENING", "thinking": "THINKING", "speaking": "SPEAKING", "notice": "HEADS UP",
         "move": "MOVE MODE"}
FONT_FILES = {                        # Windows first, then fallbacks for other systems (tests, CI)
    "ui": ("segoeui.ttf", "Inter-Regular.otf", "DejaVuSans.ttf"),
    "ui_semi": ("seguisb.ttf", "Inter-SemiBold.otf", "DejaVuSans-Bold.ttf"),
    "ui_bold": ("segoeuib.ttf", "Inter-Bold.otf", "DejaVuSans-Bold.ttf"),
    "mono": ("consola.ttf", "DejaVuSansMono.ttf"),
    "mono_bold": ("consolab.ttf", "DejaVuSansMono-Bold.ttf"),
}


# ---------------------------------------------------------------- helpers
def rgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    """Blend hex colour a toward b by t (0..1)."""
    ca, cb = rgb(a), rgb(b)
    return "#%02x%02x%02x" % tuple(int(ca[i] + (cb[i] - ca[i]) * t) for i in range(3))


def rgba(c, a=255):
    return rgb(c) + (int(a),)


@functools.lru_cache(maxsize=128)
def _font(kind, px):
    for name in FONT_FILES[kind]:
        try:
            return ImageFont.truetype(name, px)
        except OSError:
            continue
    return ImageFont.load_default(px)


def font(kind, px):
    """The font at px pixels. Fractional sizes are kept, so text grows exactly as much as the rest of the
    panel at any size (Settings > Look > Size, Windows display scaling)."""
    return _font(kind, max(6.0, round(float(px), 2)))


REF_PX = 100                          # wrap() measures text at this size, whatever size it is drawn at


@functools.lru_cache(maxsize=128)
def _ref(f):
    return f.font_variant(size=REF_PX)


def wrap(text, f, maxw):
    """Split text into lines that fit maxw pixels (long words are cut).
    Measured at one fixed size and scaled, so lines break in the same places at every panel size:
    a bigger panel is the same panel, larger, never re-flowed text."""
    try:
        maxw = maxw * REF_PX / f.size
        f = _ref(f)
    except (AttributeError, OSError, ZeroDivisionError):    # Pillow's built-in bitmap font: measure as is
        pass
    lines = []
    for para in str(text).split("\n"):
        cur = ""
        for word in para.split(" "):
            t = (cur + " " + word) if cur else word
            if f.getlength(t) <= maxw:
                cur = t
                continue
            if cur:
                lines.append(cur)
            while f.getlength(word) > maxw and len(word) > 1:
                cut = len(word)
                while cut > 1 and f.getlength(word[:cut]) > maxw:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            cur = word
        lines.append(cur)
    return lines


def wave(i, phase, speed=6.0):
    """A lively 0..1 value per bar/tick, so a voice meter doesn't move in lockstep."""
    return 0.5 + 0.5 * math.sin(i * 1.9 + phase * speed) * math.cos(i * 0.7 - phase * speed * 0.6)


@functools.lru_cache(maxsize=512)
def _soft_mask(r, blur, ring, strength20):
    """Blurred white disc/ring of radius r (supersampled px). strength20 = strength * 20."""
    pad = 3 * blur + ring + 2
    size = 2 * (r + pad) + 1
    m = Image.new("L", (size, size), 0)
    c = size // 2
    if ring:
        ImageDraw.Draw(m).ellipse((c - r, c - r, c + r, c + r), outline=255, width=ring)
    else:
        ImageDraw.Draw(m).ellipse((c - r, c - r, c + r, c + r), fill=255)
    if blur:
        m = m.filter(ImageFilter.GaussianBlur(blur))
    if strength20 != 20:
        m = m.point(lambda v: min(255, v * strength20 // 20))
    return m


class Pen:
    """Draws in logical units on a supersampled transparent image. finish() scales it down smoothly."""

    def __init__(self, w, h, k=1.0, origin=(0, 0)):
        self.k, self.s = k, k * SS
        self.ox, self.oy = origin
        self.size = (max(1, round(w * k)), max(1, round(h * k)))
        self.im = Image.new("RGBA", (max(1, round(w * self.s)), max(1, round(h * self.s))), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def P(self, *v):
        return [(x - (self.ox if i % 2 == 0 else self.oy)) * self.s for i, x in enumerate(v)]

    def W(self, width):
        return max(1, round(width * self.s))

    def rrect(self, box, r, fill=None, outline=None, width=1, d=None):
        (d or self.d).rounded_rectangle(self.P(*box), radius=r * self.s, fill=fill, outline=outline,
                                        width=self.W(width))

    def rect(self, box, fill=None, outline=None, width=1):
        self.d.rectangle(self.P(*box), fill=fill, outline=outline, width=self.W(width))

    def circle(self, cx, cy, r, fill=None, outline=None, width=1, d=None):
        (d or self.d).ellipse(self.P(cx - r, cy - r, cx + r, cy + r), fill=fill, outline=outline,
                              width=self.W(width))

    def arc(self, cx, cy, r, start, extent, fill, width=1):
        self.d.arc(self.P(cx - r, cy - r, cx + r, cy + r), start, start + extent, fill=fill, width=self.W(width))

    def line(self, pts, fill, width=1, d=None):
        (d or self.d).line(self.P(*pts), fill=fill, width=self.W(width), joint="curve")

    def bar(self, x, cy, h, w, fill):
        """A rounded pill standing on its centre (voice meters)."""
        h = max(h, w)
        self.d.rounded_rectangle(self.P(x - w / 2, cy - h / 2, x + w / 2, cy + h / 2), radius=w / 2 * self.s,
                                 fill=fill)

    def polygon(self, pts, fill=None, outline=None, width=1, d=None):
        (d or self.d).polygon(self.P(*pts), fill=fill, outline=outline, width=self.W(width))

    def glow(self, paint, color, blur, strength=1.0):
        """paint(pen, draw) draws a white shape on a mask; it's blurred and laid down in color."""
        m = Image.new("L", self.im.size, 0)
        paint(self, ImageDraw.Draw(m))
        m = m.filter(ImageFilter.GaussianBlur(blur * self.s))
        if strength != 1.0:
            m = m.point(lambda v: min(255, int(v * strength)))
        layer = Image.new("RGBA", self.im.size, rgba(color))
        layer.putalpha(m)
        self.im.alpha_composite(layer)

    def soft(self, cx, cy, r, color, blur, strength=1.0, ring=0.0):
        """A blurred disc (or ring) glow. The blurred shape is cached, so moving glows stay cheap."""
        m = _soft_mask(round(r * self.s), round(blur * self.s), round(ring * self.s), round(strength * 20))
        half = m.size[0] // 2
        x, y = round((cx - self.ox) * self.s) - half, round((cy - self.oy) * self.s) - half
        # clip to this pen's image
        sx0, sy0 = max(0, -x), max(0, -y)
        sx1, sy1 = min(m.size[0], self.im.size[0] - x), min(m.size[1], self.im.size[1] - y)
        if sx1 <= sx0 or sy1 <= sy0:
            return
        part = m.crop((sx0, sy0, sx1, sy1))
        layer = Image.new("RGBA", part.size, rgba(color))
        layer.putalpha(part)
        self.im.alpha_composite(layer, (x + sx0, y + sy0))

    def gradient(self, box, r, top, bottom, sheen=None, sheen_to=0.45, sheen_amt=0.55):
        """Rounded box filled with a top-to-bottom gradient, optionally with a glossy sheen on top."""
        x0, y0, x1, y1 = self.P(*box)
        w, h = max(1, int(x1 - x0)), max(1, int(y1 - y0))
        col = Image.new("RGBA", (1, h))
        for y in range(h):
            f = y / h
            c = mix(top, bottom, f)
            if sheen and f < sheen_to:
                c = mix(c, sheen, sheen_amt * (1 - f / sheen_to) ** 1.4)
            elif sheen and f < sheen_to + 0.04:
                c = mix(c, bottom, 0.25)
            col.putpixel((0, y), rgba(c))
        g = col.resize((w, h))
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius=r * self.s, fill=255)
        layer = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
        layer.paste(g, (int(x0), int(y0)), m)
        self.im.alpha_composite(layer)

    def finish(self):
        return self.im.resize(self.size, Image.LANCZOS)


# ---------------------------------------------------------------- looks
class Look:
    key = "base"
    width = 400
    alpha = 0.94
    animated = True
    bg = "#061520"
    fg = "#dff7ff"
    dim = "#6fa3b8"
    accent = "#35d8ff"
    q_kind, body_kind, head_kind = "ui", "ui", "ui_bold"
    q_px, body_px, head_px = 13, 14.5, 11

    MIN_W, MAX_W = 0.8, 1.8            # how far a look can be resized, as a share of its normal width

    def __init__(self, width=None, right=False):
        normal = type(self).width
        self.width = normal if not width else max(normal * self.MIN_W, min(normal * self.MAX_W, float(width)))
        self.right = bool(right)           # orb on the right-hand side of the text
        self.base = None
        self.ctx = None
        self.k = 1.0
        self.h = 0
        self.texts = []
        self.rules = []
        self._spin = {}

    def spin(self, name, speed, phase):
        """Angle (degrees) of a turning part. Integrated over time, and the speed eases toward its new
        value, so a change of state never makes a ring jump."""
        st = self._spin.setdefault(name, [0.0, 0.0, phase])
        dt = min(max(phase - st[2], 0.0), 0.1)
        st[2] = phase
        st[1] += (speed - st[1]) * min(1.0, dt * 3.0)
        st[0] = (st[0] + st[1] * dt) % 360.0
        return st[0]

    def X(self, x):
        """Mirror an x position when the orb sits on the right."""
        return self.width - x if self.right else x

    def XB(self, x0, x1):
        a, b = self.X(x0), self.X(x1)
        return min(a, b), max(a, b)

    def tx(self, orb_side, far_side):
        """Where the text starts: after the orb (orb_side) or, with the orb on the right, at far_side."""
        return far_side if self.right else orb_side

    @property
    def cx(self):
        return self.X(self.CX)

    def color(self, ctx):
        return STATE_COLORS.get(ctx["state"], self.accent) if ctx["state"] != "idle" else self.accent

    @property
    def size(self):
        return self.base.size if self.base is not None else (round(self.width * self.k), 80)

    def column(self, x, y, wrap_w, ctx, rule=None, quote=True, q_prefix="", line=1.38):
        """Lay out question (dim, quoted), optional rule, then reply. Queues text; returns bottom y."""
        k = self.k
        if ctx["user"]:
            f = font(self.q_kind, self.q_px * k)
            q = ("“%s”" % ctx["user"]) if quote else q_prefix + ctx["user"]
            for ln in wrap(q, f, wrap_w * k):
                self.texts.append((x, y, ln, f, self.dim))
                y += self.q_px * line
            y += 5
            if rule:
                self.rules.append((x, y, x + wrap_w, rule))
                y += 8
        if ctx["body"]:
            dim = ctx["body_dim"]
            px = self.q_px if dim else self.body_px
            f = font(self.q_kind if dim else self.body_kind, px * k)
            for ln in wrap(ctx["body"], f, wrap_w * k):
                self.texts.append((x, y, ln, f, self.dim if dim else self.fg))
                y += px * line
        return y

    def head(self, x, y, parts):
        """parts: [(text, colour), ...] drawn side by side in the header font. Returns the end x."""
        f = font(self.head_kind, self.head_px * self.k)
        for text, col in parts:
            self.texts.append((x, y, text, f, col))
            x += f.getlength(text) / self.k + 8
        return x

    def render(self, ctx, k=1.0):
        """Paint the still parts for this text and state."""
        self.ctx, self.k, self.texts, self.rules = ctx, k, [], []
        self.h = self.layout(ctx)
        pen = Pen(self.width, self.h, k)
        self.paint(pen, ctx)
        for x0, y, x1, col in self.rules:
            pen.line((x0, y, x1, y), col, 1)
        img = pen.finish()
        d = ImageDraw.Draw(img)
        for x, y, text, f, col in self.texts:
            d.text((round(x * k), round(y * k)), text, font=f, fill=col)
        self.base = img
        return img

    def compose(self, phase=0.0, level=0.0):
        """The full picture for one animation frame: still parts plus moving parts."""
        if self.base is None:
            return None
        img = self.base.copy()
        for box in self.sprite_boxes():
            # keep moving parts inside the panel (a box hanging off the edge would cut its glow)
            x0, y0 = max(0, box[0]), max(0, box[1])
            x1, y1 = min(self.width, box[2]), min(self.h, box[3])
            box = (x0, y0, x1, y1)
            pen = Pen(x1 - x0, y1 - y0, self.k, origin=(x0, y0))
            self.sprite(pen, box, phase, level)
            img.alpha_composite(pen.finish(), (round(x0 * self.k), round(y0 * self.k)))
        return img

    # ---- per look ----
    def layout(self, ctx):
        raise NotImplementedError

    def paint(self, pen, ctx):
        raise NotImplementedError

    def sprite_boxes(self):
        return []

    def sprite(self, pen, box, phase, level):
        pass


class ArcReactor(Look):
    """The HUD look: a reactor whose tick marks are the voice meter, brackets on the corners."""
    key, width, alpha = "hud", 420, 0.94
    R, CX, CY = 32, 54, 62

    def layout(self, ctx):
        col = self.color(ctx)
        parts = [("J.A.R.V.I.S", self.accent)] + ([("// " + ctx["word"], col)] if ctx["word"] else [])
        tx, wrap_w = self.tx(108, 18), self.width - 126
        self._line = (self.head(tx, 14, parts) + 2, tx + wrap_w)
        bottom = self.column(tx, 36, wrap_w, ctx)
        return max(bottom + 18, 126)

    def paint(self, p, ctx):
        w, h, col = self.width, self.h, self.color(ctx)
        p.rrect((0, 0, w, h), 4, fill=rgba(self.bg))
        for y in range(3, int(h), 4):                              # faint scan lines
            p.line((2, y, w - 2, y), rgba("#0a1e2b", 160), 1)
        p.rrect((0.5, 0.5, w - 0.5, h - 0.5), 4, outline="#12384a", width=1)
        if self._line[1] - self._line[0] > 10:
            p.line((self._line[0], 20, self._line[1], 20), "#1d4f63", 1)
        acc = "#ffffff" if ctx["move"] else self.accent
        L = 16
        for (x0, y0, sx, sy) in ((1, 1, 1, 1), (w - 1, 1, -1, 1), (1, h - 1, 1, -1), (w - 1, h - 1, -1, -1)):
            p.line((x0, y0 + sy * L, x0, y0, x0 + sx * L, y0), acc, 2)
        if ctx["move"]:
            p.rrect((1, 1, w - 1, h - 1), 4, outline=self.accent, width=2)
        cx, cy, R = self.cx, self.CY, self.R
        p.glow(lambda pen, d: pen.circle(cx, cy, R + 2, fill=255, d=d), col, 9, 0.8)

    def sprite_boxes(self):
        m = self.R + 26
        return [(self.cx - m, self.CY - m, self.cx + m, self.CY + m)]

    def sprite(self, p, box, phase, level):
        cx, cy, R, st = self.cx, self.CY, self.R, self.ctx["state"]
        col = self.color(self.ctx)
        for i in range(36):                         # the tick marks are the voice meter
            if st == "speaking":
                ln = 2 + level * 11 * (0.35 + 0.65 * wave(i, phase))
            elif st == "listening":
                ln = 3 + 2.5 * (0.5 + 0.5 * math.sin(phase * 4 - i * 0.35))
            elif st == "thinking":
                ln = 2 + 5 * max(0.0, math.sin(phase * 5 - i * 0.6)) ** 3
            else:
                ln = 5 if i % 3 == 0 else 3
            t = math.radians(i * 10)
            r1 = R + 4
            p.line((cx + r1 * math.cos(t), cy + r1 * math.sin(t), cx + (r1 + ln) * math.cos(t),
                    cy + (r1 + ln) * math.sin(t)), col, 1.6 if i % 3 == 0 else 1)
        speed = {"speaking": 45, "thinking": 90, "listening": 25}.get(st, 0)
        a, b = self.spin("outer", speed, phase), self.spin("inner", -speed * 1.3, phase)
        for kk in range(3):
            p.arc(cx, cy, R, 20 + 120 * kk + a, 80, col, 3)
            p.arc(cx, cy, R - 9, 80 + 120 * kk + b, 60, self.accent, 2)
        s = 9 + (4 * level if st == "speaking" else 1.5 * math.sin(phase * 3) if st != "idle" else 0)
        p.soft(cx, cy, s + 3, "#c8f4ff", 4)
        p.circle(cx, cy, s, fill="#c8f4ff")
        p.circle(cx, cy, 5, fill="#ffffff")


class HoloGlass(Look):
    """A glass card: outer glow, glossy sheen on the top half, a bright rim and a bubbly glowing orb."""
    key, width, alpha = "glass", 440, 0.96
    bg, fg, dim = "#0a2231", "#ffffff", "#86bccd"
    R, G = 18, 12                      # corner radius, room for the outer glow
    CX, CY, OR = 52, 54, 16
    BARS = 9

    def layout(self, ctx):
        G, k, col = self.G, self.k, self.color(ctx)
        tx = self.tx(86, G + 22)
        f = font("ui_semi", 16 * k)
        self.texts.append((tx, G + 10, "Jarvis", f, "#e8fbff"))
        self._pill = None
        if ctx["word"]:
            pf = font("ui", 11.5 * k)
            x = tx + f.getlength("Jarvis") / k + 12
            tw = pf.getlength(ctx["word"].lower()) / k
            self._pill = (x, G + 14, x + tw + 18, G + 32, mix(col, self.bg, 0.62))
            self.texts.append((x + 9, G + 15.5, ctx["word"].lower(), pf, mix(col, "#ffffff", 0.5)))
        bottom = self.column(tx, G + 42, self.width - 86 - G - 22, ctx)
        return max(bottom + 30 + G, 116)

    def paint(self, p, ctx):
        w, h, R, G = self.width, self.h, self.R, self.G
        box = (G, G, w - G, h - G)
        p.glow(lambda pen, d: pen.rrect(box, R, outline=255, width=4, d=d), "#35d8ff", 6, 1.6)
        p.gradient(box, R, "#17506b", "#06151f", sheen="#4fb0d0")
        edge = self.accent if ctx["move"] else "#4fe0ff"
        p.rrect((G + 2, G + 2, w - G - 2, h - G - 2), R - 2, outline=rgba("#4fe0ff", 70), width=1)
        p.rrect(box, R, outline=edge, width=2 if ctx["move"] else 1.4)
        p.line((G + R, G + 2.5, w - G - R, G + 2.5), rgba("#c8f8ff", 200), 1)
        if self._pill:
            x0, y0, x1, y1, pc = self._pill
            p.rrect((x0, y0, x1, y1), (y1 - y0) / 2, fill=pc)

    def sprite_boxes(self):
        m, G = self.OR + 34, self.G            # roomy, so the orb's glow fades out before the box edge
        b0, b1 = self.XB(G + 14, G + 24 + self.BARS * 8)    # voice bars sit under the orb
        return [(self.cx - m, self.CY - m, self.cx + m, self.CY + m), (b0, self.h - G - 32, b1, self.h - G - 6)]

    def sprite(self, p, box, phase, level):
        st, col = self.ctx["state"], self.color(self.ctx)
        if box[1] < self.CY < box[3]:              # the orb
            cx, cy, r = self.cx, self.CY, self.OR
            pulse = level * 5 if st == "speaking" else (1.5 + 1.5 * math.sin(phase * 4)) if st != "idle" else 1
            p.soft(cx, cy, r + 2 + pulse, col, 5, 1.3)
            p.circle(cx, cy, r, fill=mix(col, "#ffffff", 0.55))
            p.circle(cx + 1, cy + 1.5, r - 3, fill=mix(col, "#ffffff", 0.72))
            p.d.ellipse(p.P(cx - r + 5, cy - r + 4, cx - 2, cy - 3), fill="#f2fdff")   # bubble shine
            p.circle(cx + 6, cy + 8, 1.8, fill="#e0faff")
            return
        x0, y0, x1, y1 = box                       # voice bars: glowing pills, like the mockup
        cy = (y0 + y1) / 2
        hs = []
        for i in range(self.BARS):
            base = 0.25 + 0.75 * abs(math.sin(i * 1.3) * math.cos(i * 0.37 + 1.3))
            if st == "speaking":
                v = base * (0.35 + 0.65 * level) * (0.55 + 0.45 * wave(i, phase))
            elif st in ("listening", "thinking"):
                v = base * (0.35 + 0.15 * math.sin(phase * 4 - i * 0.6))
            else:
                v = base * 0.3
            hs.append(3.5 + 15 * min(v, 1.0))

        for i, hh in enumerate(hs):                # soft halo behind each bar (cheap, no blur per frame)
            p.bar(x0 + 6 + i * 8, cy, hh + 4, 7, rgba(col, 45))
            p.bar(x0 + 6 + i * 8, cy, hh + 2, 5.2, rgba(col, 70))
        for i, hh in enumerate(hs):
            p.bar(x0 + 6 + i * 8, cy, hh, 3.6, mix(col, "#ffffff", 0.25))


class Tactical(Look):
    key, width, alpha = "tactical", 420, 0.94
    bg, fg, dim = "#05121a", "#d6f6ff", "#5fa6bf"
    q_kind, body_kind, head_kind = "mono", "mono", "mono_bold"
    q_px, body_px, head_px = 13, 13.5, 12
    CUT, BAR = 14, 26

    def layout(self, ctx):
        tx = self.tx(78, 16)
        bottom = self.column(tx, self.BAR + 10, self.width - 94, ctx, quote=False, q_prefix="> ")
        self._cursor = (tx, bottom + 2)
        h = max(bottom + 34, 118)
        k = self.k
        hf = font(self.head_kind, self.head_px * k)
        head = "JARVIS // " + ctx["word"] if ctx["word"] else "JARVIS"
        ty = (self.BAR - self.head_px * 1.25) / 2
        self.texts.append((self.CUT + 8, ty, head, hf, "#03141c"))
        clock = time.strftime("%H:%M")
        self.texts.append((self.width - 14 - hf.getlength(clock) / k, ty, clock, hf, "#03141c"))
        return h

    def shape(self, w, h, i=0.0):
        K = self.CUT
        return (K + i, i, w - i, i, w - i, h - K - i * 0.4, w - K - i * 0.4, h - i, i, h - i, i, K + i * 0.4)

    def paint(self, p, ctx):
        w, h, col, B, K = self.width, self.h, self.color(ctx), self.BAR, self.CUT
        p.polygon(self.shape(w, h), fill=rgba(self.bg))
        grid = Image.new("L", p.im.size, 0)
        gd = ImageDraw.Draw(grid)
        for x in range(16, int(w), 16):
            gd.line(p.P(x, B, x, h), fill=255, width=max(1, round(p.s * 0.6)))
        for y in range(B + 16, int(h), 16):
            gd.line(p.P(0, y, w, y), fill=255, width=max(1, round(p.s * 0.6)))
        inside = Image.new("L", p.im.size, 0)
        ImageDraw.Draw(inside).polygon(p.P(*self.shape(w, h, 1)), fill=255)
        from PIL import ImageChops
        layer = Image.new("RGBA", p.im.size, rgba("#0f2a3a"))
        layer.putalpha(ImageChops.multiply(grid, inside))
        p.im.alpha_composite(layer)
        p.polygon((K, 0, w, 0, w, B, 0, B, 0, K), fill=col)
        edge = "#ffffff" if ctx["move"] else col
        p.polygon(self.shape(w, h, 0.5), outline=edge, width=2 if ctx["move"] else 1.2)

    def sprite_boxes(self):
        h, B = self.h, self.BAR
        cx, cy = self.X(40), B + 46
        x, y = self._cursor
        m0, m1 = self.XB(10, 80)
        return [(cx - 30, cy - 30, cx + 30, cy + 30), (m0, h - 18, m1, h - 4), (x - 2, y - 2, x + 12, y + 17)]

    @staticmethod
    def _hex(cx, cy, r):
        pts = []
        for kk in range(6):
            t = math.radians(60 * kk + 30)
            pts += [cx + r * math.cos(t), cy + r * math.sin(t)]
        return pts

    def sprite(self, p, box, phase, level):
        st, col, B = self.ctx["state"], self.color(self.ctx), self.BAR
        cx, cy = self.X(40), B + 46
        if box[0] < cx < box[2] and box[1] < cy < box[3]:
            r = 13 + (4 * level if st == "speaking" else 1.5 * math.sin(phase * 4) if st != "idle" else 0)
            p.polygon(self._hex(cx, cy, 22), outline=mix(col, "#ffffff", 0.3), width=2)
            p.soft(cx, cy, r, col, 3, 0.9)
            p.polygon(self._hex(cx, cy, r), fill=col)
        elif box[1] > self.h - 20:                 # segment meter
            lit = round(level * 10) if st == "speaking" else (int(phase * 8) % 11 if st == "thinking" else 0)
            for i in range(10):
                a, b = self.XB(14 + i * 6, 18.5 + i * 6)
                p.rrect((a, self.h - 13, b, self.h - 8.5), 1, fill=col if i < lit else "#12384a")
        elif st == "speaking" and int(phase * 2.5) % 2 == 0:   # blinking cursor
            x, y = self._cursor
            p.rect((x, y, x + 7, y + 13), fill=col)


class Waveform(Look):
    """A live voice waveform across the top instead of an orb."""
    key, width, alpha = "waveform", 420, 0.95
    bg, dim = "#08161f", "#7aa6b8"
    N, BAND = 48, 46

    def __init__(self, width=None, right=False):
        super().__init__(width, right)
        self.history = [0.0] * self.N

    def layout(self, ctx):
        B = self.BAND
        head = "JARVIS  ·  " + ctx["word"] if ctx["word"] else "JARVIS"
        self.head(16, B + 10, [(head, self.color(ctx))])
        bottom = self.column(16, B + 30, self.width - 32, ctx)
        return max(bottom + 14, B + 54)

    def paint(self, p, ctx):
        w, h, B = self.width, self.h, self.BAND
        p.rrect((0, 0, w, h), 14, fill=rgba(self.bg))
        band = Image.new("L", p.im.size, 0)
        bd = ImageDraw.Draw(band)
        p.rrect((1, 1, w - 1, h - 1), 13, fill=255, d=bd)
        bd.rectangle(p.P(0, B, w, h), fill=0)
        layer = Image.new("RGBA", p.im.size, rgba("#0c2330"))
        layer.putalpha(band)
        p.im.alpha_composite(layer)
        edge = self.accent if ctx["move"] else "#1d4558"
        p.rrect((0.5, 0.5, w - 0.5, h - 0.5), 14, outline=edge, width=2 if ctx["move"] else 1)

    def _bar_col(self, i):
        if self.ctx["state"] in ("speaking", "idle"):
            return mix(self.accent, "#3cebaa", i / self.N)
        return self.color(self.ctx)

    def sprite_boxes(self):
        return [(8, 2, self.width - 8, self.BAND)]

    def sprite(self, p, box, phase, level):
        st, n = self.ctx["state"], self.N
        self.history = self.history[1:] + [level if st == "speaking" else 0.0]
        cy = self.BAND / 2 + 1
        bw = (self.width - 32) / n
        half = n / 2
        for i in range(n):
            shape = 1 - abs(i - half) / (n / 1.5)             # taller in the middle
            if st == "speaking":                # newest voice level in the middle, rippling outwards
                age = abs(i + 0.5 - half) / half * (len(self.history) - 1) * 0.5
                lo = int(age)
                f = age - lo
                h_now = self.history[-1 - lo] * (1 - f) + self.history[-2 - lo] * f
                v = h_now * (0.55 + 0.45 * wave(i, phase, 4.0)) * shape * 1.7
            elif st == "listening":
                v = 0.25 * (0.5 + 0.5 * math.sin(phase * 5 - i * 0.3)) * shape
            elif st == "thinking":
                v = 0.45 * max(0.0, math.sin(phase * 4 - i * 0.25)) ** 4
            else:
                v = 0.0
            p.bar(16 + i * bw + bw / 2, cy, 3 + 32 * min(v, 1.0), max(2.5, bw * 0.55), self._bar_col(i))


class Orbit(Look):
    """A rotating ring beside a speech bubble; the gap between them is see-through."""
    key, width, alpha = "orbit", 476, 0.96
    bg, dim = "#081a24", "#7aa6b8"
    R, CX = 52, 62
    BX = 132

    def layout(self, ctx):
        tx, wrap_w = self.tx(self.BX + 22, 18), self.width - self.BX - 40
        head = "JARVIS  ·  " + ctx["word"] if ctx["word"] else "JARVIS"
        self.head(tx, 16, [(head, self.color(ctx))])
        bottom = self.column(tx, 36, wrap_w, ctx, rule="#163545")
        h = max(bottom + 16, 2 * self.R + 24)
        self._cy = h / 2
        return h

    def paint(self, p, ctx):
        w, h, BX, col = self.width, self.h, self.BX, self.color(ctx)
        cx, cy, R = self.cx, self._cy, self.R
        edge = self.accent if ctx["move"] else "#2c6a82"
        p.glow(lambda pen, d: pen.circle(cx, cy, R, fill=255, d=d), col, 9, 0.9)
        X = self.X
        b0, b1 = self.XB(BX, w - 1)                  # the speech bubble, on the far side from the ring
        p.rrect((b0, 1, b1, h - 1), 16, fill=rgba(self.bg), outline=edge, width=2 if ctx["move"] else 1)
        p.polygon((X(BX + 1.5), cy - 9, X(BX - 11), cy, X(BX + 1.5), cy + 9), fill=rgba(self.bg))
        p.line((X(BX + 0.5), cy - 9, X(BX - 11), cy, X(BX + 0.5), cy + 9), edge, 1)
        s0, s1 = self.XB(BX + 6, BX + 9)
        p.rrect((s0, 16, s1, h - 16), 1.5, fill=col)
        p.circle(cx, cy, R, fill="#061520", outline="#1d4f63", width=1)
        p.circle(cx, cy, 26, fill=mix(col, "#061520", 0.86))
        for kk in range(48):                         # fixed tick ring
            t = math.radians(kk * 7.5)
            r1, r2 = R - 5, R - (8.5 if kk % 4 == 0 else 6.5)
            p.line((cx + r1 * math.cos(t), cy + r1 * math.sin(t), cx + r2 * math.cos(t), cy + r2 * math.sin(t)),
                   "#2a5f76", 1)

    def sprite_boxes(self):
        m = self.R + 14
        return [(self.cx - m, self._cy - m, self.cx + m, self._cy + m)]

    def sprite(self, p, box, phase, level):
        cx, cy, R, st = self.cx, self._cy, self.R, self.ctx["state"]
        col = self.color(self.ctx)
        spd = {"speaking": 1.0, "thinking": 1.6, "listening": 0.6}.get(st, 0.0)
        a1, a2 = self.spin("a1", 40 * spd, phase), self.spin("a2", -55 * spd, phase)
        a3 = self.spin("a3", 80 * spd, phase)
        m1, m2 = self.spin("m1", 30 * spd, phase), self.spin("m2", 45 * spd, phase)
        for kk in range(4):
            p.arc(cx, cy, R - 12, 90 * kk + a1, 56, col, 3)
        for kk in range(3):
            p.arc(cx, cy, R - 20, 40 + 120 * kk + a2, 70, self.accent, 2)
        for kk in range(6):
            p.arc(cx, cy, R - 27, 60 * kk + a3, 28, "#2a8fb0", 1.2)
        for kk, ang in enumerate((m1, m2 + 180)):    # two moons on the rim
            t = math.radians(ang - 90)
            x, y = cx + (R - 1) * math.cos(t), cy + (R - 1) * math.sin(t)
            p.soft(x, y, 4, col, 2, 1.2)
            p.circle(x, y, 2.6, fill=mix(col, "#ffffff", 0.4))
        s = 11 + (6 * level if st == "speaking" else 1.5 * math.sin(phase * 3) if st != "idle" else 0)
        p.soft(cx, cy, s + 4, col, 5)
        p.circle(cx, cy, s, fill="#bff3ff")
        p.circle(cx, cy, 5, fill="#ffffff")


class Neon(Look):
    key, width, alpha = "neon", 448, 0.96
    bg, fg, dim = "#07050d", "#f5eaff", "#b08fc4"
    PINK = "#ff3cc8"
    G = 14                             # room for the neon glow to fade out completely
    CX, CY, OR = 52, 54, 15

    def layout(self, ctx):
        G = self.G
        parts = [("JARVIS", self.accent)] + ([(ctx["word"], "#ff6fd8")] if ctx["word"] else [])
        tx = self.tx(86, G + 18)
        self.head(tx, G + 14, parts)
        bottom = self.column(tx, G + 32, self.width - 86 - G - 18, ctx)
        return max(bottom + 16 + G, 100)

    def paint(self, p, ctx):
        w, h, G = self.width, self.h, self.G
        box = (G, G, w - G, h - G)
        # neon edge: a cyan-to-pink sweep, laid down through the outline (and a blurred copy for the glow)
        grad = Image.linear_gradient("L").rotate(90).transpose(Image.FLIP_LEFT_RIGHT).resize(p.im.size)
        sweep = Image.composite(Image.new("RGBA", p.im.size, rgba(self.PINK)),
                                Image.new("RGBA", p.im.size, rgba(self.accent)), grad)
        glow = Image.new("L", p.im.size, 0)
        p.rrect(box, 12, outline=255, width=5, d=ImageDraw.Draw(glow))
        glow = glow.filter(ImageFilter.GaussianBlur(6 * p.s)).point(lambda v: min(255, v * 2))
        layer = sweep.copy()
        layer.putalpha(glow)
        p.im.alpha_composite(layer)
        p.rrect(box, 12, fill=rgba(self.bg))
        edge = Image.new("L", p.im.size, 0)
        p.rrect(box, 12, outline=255, width=2, d=ImageDraw.Draw(edge))
        layer = sweep.copy()
        layer.putalpha(edge)
        p.im.alpha_composite(layer)
        if ctx["move"]:
            p.rrect((G + 3, G + 3, w - G - 3, h - G - 3), 10, outline="#ffffff", width=1)

    def sprite_boxes(self):
        m = self.OR + 22
        return [(self.cx - m, self.CY - m, self.cx + m, self.CY + m)]

    def sprite(self, p, box, phase, level):
        cx, cy, r, st = self.cx, self.CY, self.OR, self.ctx["state"]
        pp = level * 4 if st == "speaking" else (1.2 * math.sin(phase * 4) if st != "idle" else 0)
        p.soft(cx, cy, r + pp, self.PINK, 3.5, 1.8, ring=3)
        p.circle(cx, cy, r + pp, outline="#ff7de0", width=2)
        p.soft(cx, cy, 5 + pp, self.color(self.ctx), 3, 1.2)
        p.circle(cx, cy, 5 + pp, fill=self.color(self.ctx))


class Minimal(Look):
    key, width, alpha, animated = "minimal", 360, 0.97, False
    bg, fg, dim, accent = "#2b2d31", "#f1f3f4", "#a1a5ab", "#8ab4f8"

    def color(self, ctx):
        return self.accent

    def layout(self, ctx):
        k = self.k
        tx = self.tx(36, 16)
        f = font("ui_semi", 13.5 * k)
        self.texts.append((tx, 12, "Jarvis", f, self.fg))
        if ctx["word"]:
            self.texts.append((tx + f.getlength("Jarvis") / k + 8, 12.5, "·  " + ctx["word"].lower(),
                               font("ui", 13 * k), self.dim))
        bottom = self.column(tx, 34, self.width - 52, ctx)
        return max(bottom + 12, 52)

    def paint(self, p, ctx):
        w, h = self.width, self.h
        edge = self.accent if ctx["move"] else "#3a3c42"
        p.rrect((0.5, 0.5, w - 0.5, h - 0.5), 10, fill=rgba(self.bg), outline=edge, width=2 if ctx["move"] else 1)
        p.circle(self.X(21), 21.5, 5, fill=self.accent)


LOOKS = {cls.key: cls for cls in (ArcReactor, HoloGlass, Tactical, Waveform, Orbit, Neon, Minimal)}
LABELS = {"hud": "Arc Reactor (glowing orb)", "glass": "Holo Glass", "tactical": "Tactical",
          "waveform": "Waveform", "orbit": "Orbit", "neon": "Neon", "minimal": "Minimal"}


def get(key, width=None, right=False):
    """A look by its settings key. width: the user's resized width (None = normal). right: orb on the right."""
    return LOOKS.get(key, ArcReactor)(width, right)
