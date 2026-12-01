"""The looks of the on-screen panel (Settings > General > "Look of the on-screen panel").

Each look draws the whole panel on a Tk canvas in draw() (only when the text or state changes) and
moves a few items in frame() (about 30 times a second, only while Jarvis listens, thinks or speaks).
Everything is plain canvas shapes: no images, no graphics card. Corners and the gap around the Orbit
ring use OUTSIDE, which overlay.py makes see-through on Windows (-transparentcolor).
"""
import math
import time

OUTSIDE = "#010203"                   # made transparent on Windows; never used inside a look
STATE_COLORS = {"idle": "#35d8ff", "listening": "#3cebaa", "thinking": "#ffbe3c", "speaking": "#78dcff",
                "notice": "#ffbe3c"}
WORDS = {"listening": "LISTENING", "thinking": "THINKING", "speaking": "SPEAKING", "notice": "HEADS UP",
         "move": "MOVE MODE"}
UI, MONO = "Segoe UI", "Consolas"


def mix(a, b, t):
    """Blend hex colour a toward b by t (0..1)."""
    a, b = a.lstrip("#"), b.lstrip("#")
    ca = [int(a[i:i + 2], 16) for i in (0, 2, 4)]
    cb = [int(b[i:i + 2], 16) for i in (0, 2, 4)]
    return "#%02x%02x%02x" % tuple(int(ca[i] + (cb[i] - ca[i]) * t) for i in range(3))


_ids = [0]


def rrect(c, x0, y0, x1, y1, r, fill="", outline="", width=1):
    """Rounded rectangle from arcs and lines (Tk has none). Returns one tag that names all its parts."""
    _ids[0] += 1
    tag = "rr%d" % _ids[0]
    d = 2 * r
    if fill:
        kw = {"fill": fill, "outline": fill, "tags": tag}
        c.create_rectangle(x0 + r, y0, x1 - r, y1, **kw)
        c.create_rectangle(x0, y0 + r, x1, y1 - r, **kw)
        for ax, ay in ((x0, y0), (x1 - d, y0), (x0, y1 - d), (x1 - d, y1 - d)):
            c.create_oval(ax, ay, ax + d, ay + d, **kw)
    if outline:
        kw = {"fill": outline, "width": width, "tags": tag}
        c.create_line(x0 + r, y0, x1 - r, y0, **kw)
        c.create_line(x0 + r, y1, x1 - r, y1, **kw)
        c.create_line(x0, y0 + r, x0, y1 - r, **kw)
        c.create_line(x1, y0 + r, x1, y1 - r, **kw)
        for (ax, ay), start in (((x0, y0), 90), ((x1 - d, y0), 0), ((x0, y1 - d), 180), ((x1 - d, y1 - d), 270)):
            c.create_arc(ax, ay, ax + d, ay + d, start=start, extent=90, style="arc", outline=outline,
                         width=width, tags=tag)
    return tag


def wave(i, phase, speed=9.0):
    """A lively 0..1 value per bar/tick, so a voice meter doesn't move in lockstep."""
    return 0.5 + 0.5 * math.sin(i * 1.9 + phase * speed) * math.cos(i * 0.7 - phase * speed * 0.6)


class Look:
    key = "base"
    width = 400
    alpha = 0.92
    animated = True
    bg = "#061520"
    fg = "#dff7ff"
    dim = "#6fa3b8"
    accent = "#35d8ff"
    q_font = (UI, 10)
    body_font = (UI, 11)
    head_font = (UI, 8, "bold")

    def __init__(self):
        self.items = {}
        self._col = None

    # ---- helpers ----
    def color(self, ctx):
        return STATE_COLORS.get(ctx["state"], self.accent) if ctx["state"] != "idle" else self.accent

    def text_column(self, c, x, y, wrap, ctx, rule=None, quote=True, q_prefix=""):
        """Question (dim, quoted), optional thin rule, then the reply. Returns the bottom y."""
        if ctx["user"]:
            q = ("“%s”" % ctx["user"]) if quote else q_prefix + ctx["user"]
            it = c.create_text(x, y, text=q, anchor="nw", fill=self.dim, width=wrap, font=self.q_font)
            y = c.bbox(it)[3] + 6
            if rule:
                c.create_line(x, y, x + wrap, y, fill=rule)
                y += 7
        if ctx["body"]:
            it = c.create_text(x, y, text=ctx["body"], anchor="nw", width=wrap,
                               fill=self.dim if ctx["body_dim"] else self.fg,
                               font=self.q_font if ctx["body_dim"] else self.body_font)
            y = c.bbox(it)[3] + 2
        return y

    def recolor(self, c, col, tags):
        """Repaint state-coloured items only when the state colour changed."""
        if col == self._col:
            return
        self._col = col
        for tag, opt in tags:
            for it in c.find_withtag(tag):
                c.itemconfig(it, **{opt: col})

    # ---- interface ----
    def draw(self, c, ctx):          # returns (w, h)
        raise NotImplementedError

    def frame(self, c, ctx, phase, level):
        pass


class ArcReactor(Look):
    """The HUD look: a reactor whose tick marks are the voice meter, brackets on the corners."""
    key, width, alpha = "hud", 420, 0.92
    R, CX, CY = 32, 54, 60

    def draw(self, c, ctx):
        w, col = self.width, self.color(ctx)
        tx = 108
        c.create_text(tx, 14, text="J.A.R.V.I.S", anchor="nw", fill=self.accent, font=self.head_font, tags="head")
        lw = c.bbox("head")[2]
        x = lw + 10
        if ctx["word"]:
            it = c.create_text(x, 14, text="// " + ctx["word"], anchor="nw", fill=col, font=self.head_font,
                               tags="scol_fill")
            x = c.bbox(it)[2] + 10
        y_line = (c.bbox("head")[1] + c.bbox("head")[3]) // 2
        c.create_line(x, y_line, w - 18, y_line, fill="#1d4f63")
        bottom = self.text_column(c, tx, 36, w - tx - 18, ctx)
        h = max(bottom + 18, 124)
        bg = c.create_rectangle(0, 0, w, h, fill=self.bg, outline="#12384a")
        lines = [c.create_line(1, y, w - 1, y, fill="#071924") for y in range(3, h, 4)]   # scan lines
        acc = "#ffffff" if ctx["move"] else self.accent
        L = 16
        for (x0, y0, sx, sy) in ((0, 0, 1, 1), (w - 1, 0, -1, 1), (0, h - 1, 1, -1), (w - 1, h - 1, -1, -1)):
            c.create_line(x0, y0 + sy * L, x0, y0, x0 + sx * L, y0, fill=acc, width=2)
        if ctx["move"]:
            c.create_rectangle(1, 1, w - 2, h - 2, outline=self.accent, width=2)
        for it in [bg] + lines:
            c.tag_lower(it)
        # reactor
        cx, cy, R = self.CX, self.CY, self.R
        c.create_oval(cx - R - 2, cy - R - 2, cx + R + 2, cy + R + 2, fill=mix(col, self.bg, 0.86), outline="",
                      tags="glow")
        c.create_oval(cx - R + 10, cy - R + 10, cx + R - 10, cy + R - 10, fill=mix(col, self.bg, 0.7),
                      outline="", tags="glow")
        self.items = {"ticks": [], "outer": [], "inner": []}
        for i in range(36):
            self.items["ticks"].append(c.create_line(0, 0, 0, 0, fill=col, width=2 if i % 3 == 0 else 1,
                                                     tags="scol_fill"))
        for s in (20, 140, 260):
            self.items["outer"].append(c.create_arc(cx - R, cy - R, cx + R, cy + R, start=s, extent=80,
                                                    style="arc", outline=col, width=3, tags="scol_outline"))
        r = R - 9
        for s in (80, 200, 320):
            self.items["inner"].append(c.create_arc(cx - r, cy - r, cx + r, cy + r, start=s, extent=60,
                                                    style="arc", outline=self.accent, width=2))
        self.items["core"] = c.create_oval(0, 0, 0, 0, fill="#c8f4ff", outline="")
        self.items["hot"] = c.create_oval(cx - 5, cy - 5, cx + 5, cy + 5, fill="#ffffff", outline="")
        self._col = col
        self.frame(c, ctx, 0.0, 0.0)
        return w, h

    def frame(self, c, ctx, phase, level):
        cx, cy, R = self.CX, self.CY, self.R
        st = ctx["state"]
        for i, it in enumerate(self.items["ticks"]):
            if st == "speaking":                     # the tick marks are the voice meter
                ln = 2 + level * 11 * (0.35 + 0.65 * wave(i, phase))
            elif st == "listening":
                ln = 3 + 2.5 * (0.5 + 0.5 * math.sin(phase * 4 - i * 0.35))
            elif st == "thinking":
                ln = 2 + 5 * max(0.0, math.sin(phase * 5 - i * 0.6)) ** 3
            else:
                ln = 5 if i % 3 == 0 else 3
            t = math.radians(i * 10)
            r1 = R + 4
            c.coords(it, cx + r1 * math.cos(t), cy + r1 * math.sin(t),
                     cx + (r1 + ln) * math.cos(t), cy + (r1 + ln) * math.sin(t))
        spin = {"speaking": 70, "thinking": 160, "listening": 40}.get(st, 0)
        for k, it in enumerate(self.items["outer"]):
            c.itemconfig(it, start=(20 + 120 * k + phase * spin) % 360)
        for k, it in enumerate(self.items["inner"]):
            c.itemconfig(it, start=(80 + 120 * k - phase * spin * 1.4) % 360)
        s = 9 + (4 * level if st == "speaking" else 1.5 * math.sin(phase * 3) if st != "idle" else 0)
        c.coords(self.items["core"], cx - s, cy - s, cx + s, cy + s)


class HoloGlass(Look):
    """A glass card: outer glow, glossy sheen on the top half, a bright rim and a bubbly glowing orb."""
    key, width, alpha = "glass", 428, 0.94
    bg, fg, dim = "#0a2231", "#ffffff", "#86bccd"
    R, G = 18, 8                      # corner radius, room for the outer glow
    TOP, BOTTOM, SHEEN = "#17506b", "#06151f", "#4fb0d0"
    CX, CY, OR = 48, 50, 16
    GLOW = 9

    def draw(self, c, ctx):
        w, col, R, G = self.width, self.color(ctx), self.R, self.G
        tx = 82
        c.create_text(tx, G + 14, text="Jarvis", anchor="nw", fill="#e8fbff", font=(UI, 12, "bold"), tags="name")
        if ctx["word"]:
            nb = c.bbox("name")
            t = c.create_text(nb[2] + 18, (nb[1] + nb[3]) // 2, text=ctx["word"].lower(), anchor="w",
                              fill=mix(col, "#ffffff", 0.45), font=(UI, 9))
            pb = c.bbox(t)
            pill = rrect(c, pb[0] - 9, pb[1] - 2, pb[2] + 9, pb[3] + 2, 8, fill=mix(col, self.bg, 0.65),
                         outline="")
            c.tag_raise(t, pill)
        bottom = self.text_column(c, tx, G + 42, w - tx - G - 20, ctx)
        h = max(bottom + 30 + G, 112)
        x0, y0, x1, y1 = G, G, w - 1 - G, h - 1 - G
        ch = y1 - y0
        back = []
        for k, t in enumerate((0.9, 0.8, 0.68, 0.55)):  # outer glow, fading out from the rim
            d = G - 1 - k * 2
            back.append(rrect(c, x0 - d, y0 - d, x1 + d, y1 + d, R + d, fill="",
                              outline=mix("#4fe0ff", OUTSIDE, t), width=2))
        for i in range(0, ch, 2):                       # glass: gradient plus a sheen on the top half
            dy = min(i, ch - 1 - i)
            inset = R - math.sqrt(max(R * R - (R - dy) ** 2, 0)) if dy < R else 0
            f = i / ch
            colr = mix(self.TOP, self.BOTTOM, f)
            if f < 0.45:                                # glossy band, strongest just under the rim
                colr = mix(colr, self.SHEEN, 0.55 * (1 - f / 0.45) ** 1.4)
            elif f < 0.5:                               # crisp edge where the gloss ends
                colr = mix(colr, self.BOTTOM, 0.25)
            back.append(c.create_line(x0 + inset, y0 + i, x1 - inset, y0 + i, fill=colr, width=2))
        edge = self.accent if ctx["move"] else "#4fe0ff"
        back.append(rrect(c, x0 + 2, y0 + 2, x1 - 2, y1 - 2, R - 2, fill="", outline=mix("#4fe0ff", self.bg, 0.55)))
        back.append(rrect(c, x0, y0, x1, y1, R, fill="", outline=edge, width=2))
        back.append(c.create_line(x0 + R, y0 + 3, x1 - R, y0 + 3, fill="#b5f6ff"))     # top highlight
        back.append(c.create_line(x0 + R + 30, y0 + 5, x0 + 160, y0 + 5, fill="#7fe3fb"))
        for it in reversed(back):
            c.tag_lower(it)
        cx, cy, r = self.CX, self.CY, self.OR
        self.items = {"halo": [c.create_oval(0, 0, 0, 0, fill=mix(col, self.TOP, 0.94 - 0.07 * k), outline="")
                               for k in range(self.GLOW)]}     # many close, faint steps: a soft glow, no edge
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=mix(col, "#ffffff", 0.5), outline="")
        c.create_oval(cx - r + 3, cy - r + 3, cx + r - 3, cy + r - 3, fill=mix(col, "#ffffff", 0.7), outline="")
        c.create_oval(cx - r + 5, cy - r + 4, cx - 2, cy - 3, fill="#f2fdff", outline="")   # bubble shine
        c.create_oval(cx + 4, cy + 6, cx + 8, cy + 10, fill="#e0faff", outline="")
        self.items["bars"] = [c.create_line(0, 0, 0, 0, fill=col, width=3, capstyle="round")
                              for _ in range(8)]
        self._h = h
        self.frame(c, ctx, 0.0, 0.0)
        return w, h

    def frame(self, c, ctx, phase, level):
        cx, cy, r, st = self.CX, self.CY, self.OR, ctx["state"]
        pulse = level * 5 if st == "speaking" else (1.5 + 1.5 * math.sin(phase * 4)) if st != "idle" else 1
        for k, it in enumerate(self.items["halo"]):     # widest (faintest) first, so brighter rings sit on top
            g = r + 1 + (self.GLOW - k) * 1.3 + pulse * (self.GLOW - k) / self.GLOW
            c.coords(it, cx - g, cy - g, cx + g, cy + g)
        y = self._h - self.G - 18
        for i, it in enumerate(self.items["bars"]):
            v = level * wave(i, phase) if st == "speaking" else 0.12
            hh = 2 + 10 * v
            x = self.G + 22 + i * 7
            c.coords(it, x, y - hh / 2, x, y + hh / 2)


class Tactical(Look):
    key, width, alpha = "tactical", 420, 0.92
    bg, fg, dim = "#05121a", "#d6f6ff", "#5fa6bf"
    q_font, body_font, head_font = (MONO, 10), (MONO, 10), (MONO, 9, "bold")
    CUT, BAR = 14, 24

    def draw(self, c, ctx):
        w, col, K, B = self.width, self.color(ctx), self.CUT, self.BAR
        tx = 78
        bottom = self.text_column(c, tx, B + 10, w - tx - 16, ctx, quote=False, q_prefix="> ")
        self.items = {"cursor": c.create_rectangle(tx, bottom + 2, tx + 7, bottom + 15, fill=col, outline="",
                                                   state="hidden")}
        h = max(bottom + 34, 116)
        back = [c.create_rectangle(0, 0, w, h, fill=self.bg, outline="")]
        back += [c.create_line(x, B, x, h, fill="#0a1d28") for x in range(16, w, 16)]
        back += [c.create_line(0, y, w, y, fill="#0a1d28") for y in range(B + 16, h, 16)]
        back.append(c.create_rectangle(0, 0, w, B, fill=col, outline="", tags="scol_fill"))
        back.append(c.create_polygon(0, 0, K, 0, 0, K, fill=OUTSIDE, outline=""))
        back.append(c.create_polygon(w, h, w - K, h, w, h - K, fill=OUTSIDE, outline=""))
        edge = "#ffffff" if ctx["move"] else col
        back.append(c.create_line(K, 0, w - 1, 0, w - 1, h - K, w - K, h - 1, 0, h - 1, 0, K, K, 0,
                                  fill=edge, width=2 if ctx["move"] else 1))
        for it in reversed(back):
            c.tag_lower(it)
        head = "JARVIS // " + ctx["word"] if ctx["word"] else "JARVIS"
        c.create_text(K + 8, B // 2, text=head, anchor="w", fill="#03141c", font=self.head_font)
        c.create_text(w - 14, B // 2, text=time.strftime("%H:%M"), anchor="e", fill="#03141c", font=self.head_font)
        cx, cy = 40, B + 46
        self.items["hex_out"] = c.create_polygon(self._hex(cx, cy, 22), fill="", outline=col, width=2)
        self.items["hex_in"] = c.create_polygon(self._hex(cx, cy, 13), fill=col, outline="")
        self.items["meter"] = [c.create_rectangle(14 + i * 6, h - 13, 18 + i * 6, h - 9, fill="#12384a",
                                                  outline="") for i in range(10)]
        self._c, self._col = (cx, cy), col
        self.frame(c, ctx, 0.0, 0.0)
        return w, h

    @staticmethod
    def _hex(cx, cy, r):
        pts = []
        for k in range(6):
            t = math.radians(60 * k + 30)
            pts += [cx + r * math.cos(t), cy + r * math.sin(t)]
        return pts

    def frame(self, c, ctx, phase, level):
        st, col = ctx["state"], self._col
        cx, cy = self._c
        r = 13 + (4 * level if st == "speaking" else 1.5 * math.sin(phase * 4) if st != "idle" else 0)
        c.coords(self.items["hex_in"], *self._hex(cx, cy, r))
        lit = round(level * 10) if st == "speaking" else (int(phase * 8) % 11 if st == "thinking" else 0)
        for i, it in enumerate(self.items["meter"]):
            c.itemconfig(it, fill=col if i < lit else "#12384a")
        blink = st == "speaking" and int(phase * 2.5) % 2 == 0
        c.itemconfig(self.items["cursor"], state="normal" if blink else "hidden")


class Waveform(Look):
    """A live voice waveform across the top: rounded bars that glow, tallest in the middle."""
    key, width, alpha = "waveform", 420, 0.94
    bg, dim = "#08161f", "#7aa6b8"
    BANDC = "#0b2230"
    N, BAND = 46, 54

    def __init__(self):
        super().__init__()
        self.smooth = 0.0

    def draw(self, c, ctx):
        w, col, B = self.width, self.color(ctx), self.BAND
        head = "JARVIS  \u00b7  " + ctx["word"] if ctx["word"] else "JARVIS"
        c.create_text(16, B + 12, text=head, anchor="nw", fill=col, font=self.head_font)
        bottom = self.text_column(c, 16, B + 32, w - 32, ctx)
        h = max(bottom + 14, B + 56)
        back = [rrect(c, 0, 0, w - 1, h - 1, 14, fill=self.bg, outline=self.accent if ctx["move"] else "#1d4558",
                      width=2 if ctx["move"] else 1)]
        for y in range(1, B, 2):                     # band: lighter in the middle, like a lit screen
            t = abs(y - B / 2) / (B / 2)
            inset = 14 - math.sqrt(max(14 * 14 - (14 - y) ** 2, 0)) if y < 14 else 1
            back.append(c.create_line(inset, y, w - inset, y, fill=mix("#0f2d3d", self.BANDC, t), width=2))
        back.append(c.create_line(1, B, w - 2, B, fill="#163a4c"))
        back.append(c.create_line(16, B / 2, w - 16, B / 2, fill="#123142"))     # faint centre line
        for it in reversed(back):
            c.tag_lower(it)
        bw = (w - 32) / self.N
        thick = max(2, int(bw * 0.5))
        self.items = {"glow": [], "bars": []}
        for i in range(self.N):
            bc = self._bar_col(ctx, i)
            self.items["glow"].append(c.create_line(0, 0, 0, 0, width=thick + 3, capstyle="round",
                                                    fill=mix(bc, self.BANDC, 0.84)))
        for i in range(self.N):
            self.items["bars"].append(c.create_line(0, 0, 0, 0, width=thick, capstyle="round",
                                                    fill=self._bar_col(ctx, i)))
        self._bw = bw
        self.frame(c, ctx, 0.0, 0.0)
        return w, h

    def _bar_col(self, ctx, i):
        if ctx["state"] in ("speaking", "idle"):
            return mix(self.accent, "#3cebaa", i / (self.N - 1))
        return self.color(ctx)

    def frame(self, c, ctx, phase, level):
        st, n = ctx["state"], self.N
        self.smooth += (level - self.smooth) * 0.35          # ease, so bars don't jump frame to frame
        cy = self.BAND / 2
        for i in range(n):
            u = (i - (n - 1) / 2) / ((n - 1) / 2)          # -1 .. 1 across the band
            shape = 0.12 + 0.88 * math.cos(u * math.pi / 2) ** 2
            if st == "speaking":
                v = (0.15 + 0.85 * self.smooth) * (0.35 + 0.65 * wave(i, phase, 7.0)) * shape * 1.45
            elif st == "listening":
                v = 0.18 + 0.14 * math.sin(phase * 4 - i * 0.35)
                v *= shape
            elif st == "thinking":
                v = 0.12 + 0.5 * max(0.0, math.sin(phase * 3.5 - i * 0.22)) ** 6
            else:
                v = 0.1 * shape + 0.04
            hh = 3 + (self.BAND - 18) * min(v, 1.0)
            x = 16 + i * self._bw + self._bw / 2
            for key in ("glow", "bars"):
                c.coords(self.items[key][i], x, cy - hh / 2, x, cy + hh / 2)


class Orbit(Look):
    """A rotating ring beside a speech bubble. The gap between them is see-through on Windows."""
    key, width, alpha = "orbit", 470, 0.94
    bg, dim = "#081a24", "#7aa6b8"
    R, CX = 52, 58
    BX = 128

    def draw(self, c, ctx):
        w, col, BX = self.width, self.color(ctx), self.BX
        tx = BX + 22
        head = "JARVIS  ·  " + ctx["word"] if ctx["word"] else "JARVIS"
        c.create_text(tx, 16, text=head, anchor="nw", fill=col, font=self.head_font, tags="scol_fill")
        bottom = self.text_column(c, tx, 36, w - tx - 18, ctx, rule="#163545")
        h = max(bottom + 16, 2 * self.R + 16)
        cy = h / 2
        edge = self.accent if ctx["move"] else "#2c6a82"
        back = [rrect(c, BX, 1, w - 1, h - 1, 16, fill=self.bg, outline=edge, width=2 if ctx["move"] else 1),
                c.create_rectangle(BX + 6, 16, BX + 9, h - 16, fill=col, outline="", tags="scol_fill"),
                c.create_polygon(BX + 1, cy - 9, BX - 11, cy, BX + 1, cy + 9, fill=self.bg, outline=""),
                c.create_line(BX, cy - 9, BX - 11, cy, BX, cy + 9, fill=edge)]
        for it in reversed(back):
            c.tag_lower(it)
        cx, R = self.CX, self.R
        # ring body: soft rim, dark face, faint inner glow
        c.create_oval(cx - R - 1, cy - R - 1, cx + R + 1, cy + R + 1, fill=mix(col, OUTSIDE, 0.75), outline="")
        c.create_oval(cx - R + 2, cy - R + 2, cx + R - 2, cy + R - 2, fill="#061520", outline="#1d4f63")
        c.create_oval(cx - 26, cy - 26, cx + 26, cy + 26, fill=mix(col, "#061520", 0.88), outline="")
        for k in range(48):                           # fixed tick ring
            t = math.radians(k * 7.5)
            r1, r2 = R - 5, R - (8 if k % 4 == 0 else 6)
            c.create_line(cx + r1 * math.cos(t), cy + r1 * math.sin(t), cx + r2 * math.cos(t),
                          cy + r2 * math.sin(t), fill="#1d4f63")
        self.items = {"a1": [], "a2": [], "a3": []}
        for s in (0, 90, 180, 270):
            r = R - 12
            self.items["a1"].append(c.create_arc(cx - r, cy - r, cx + r, cy + r, start=s, extent=56, style="arc",
                                                 outline=col, width=3, tags="scol_outline"))
        for s in (40, 160, 280):
            r = R - 20
            self.items["a2"].append(c.create_arc(cx - r, cy - r, cx + r, cy + r, start=s, extent=70, style="arc",
                                                 outline=self.accent, width=2))
        for s in range(0, 360, 60):
            r = R - 27
            self.items["a3"].append(c.create_arc(cx - r, cy - r, cx + r, cy + r, start=s, extent=28, style="arc",
                                                 outline="#2a8fb0", width=1))
        self.items["dots"] = [c.create_oval(0, 0, 0, 0, fill=col, outline="", tags="scol_fill") for _ in range(2)]
        self.items["halo"] = c.create_oval(0, 0, 0, 0, fill=mix(col, "#061520", 0.55), outline="")
        self.items["core"] = c.create_oval(0, 0, 0, 0, fill="#bff3ff", outline="")
        c.create_oval(cx - 5, cy - 5, cx + 5, cy + 5, fill="#ffffff", outline="")
        self._cy = cy
        self.frame(c, ctx, 0.0, 0.0)
        return w, h

    def frame(self, c, ctx, phase, level):
        cx, cy, R, st = self.CX, self._cy, self.R, ctx["state"]
        spd = {"speaking": 1.0, "thinking": 2.2, "listening": 0.6}.get(st, 0.0)
        for k, it in enumerate(self.items["a1"]):
            c.itemconfig(it, start=(90 * k + phase * 50 * spd) % 360)
        for k, it in enumerate(self.items["a2"]):
            c.itemconfig(it, start=(40 + 120 * k - phase * 80 * spd) % 360)
        for k, it in enumerate(self.items["a3"]):
            c.itemconfig(it, start=(60 * k + phase * 140 * spd) % 360)
        for k, it in enumerate(self.items["dots"]):    # two moons on the rim
            t = math.radians((k * 180 + phase * (35 + 25 * k) * max(spd, 0.0)) % 360 - 90)
            x, y = cx + (R - 1) * math.cos(t), cy + (R - 1) * math.sin(t)
            c.coords(it, x - 3, y - 3, x + 3, y + 3)
        s = 11 + (6 * level if st == "speaking" else 1.5 * math.sin(phase * 3) if st != "idle" else 0)
        c.coords(self.items["halo"], cx - s - 5, cy - s - 5, cx + s + 5, cy + s + 5)
        c.coords(self.items["core"], cx - s, cy - s, cx + s, cy + s)


class Neon(Look):
    key, width, alpha = "neon", 420, 0.94
    bg, fg, dim = "#07050d", "#f5eaff", "#b08fc4"
    PINK = "#ff3cc8"
    CX, CY, OR = 38, 40, 15

    def draw(self, c, ctx):
        w, col = self.width, self.color(ctx)
        tx = 72
        c.create_text(tx, 14, text="JARVIS", anchor="nw", fill=self.accent, font=self.head_font, tags="j")
        if ctx["word"]:
            c.create_text(c.bbox("j")[2] + 14, 14, text=ctx["word"], anchor="nw", fill="#ff6fd8",
                          font=self.head_font)
        bottom = self.text_column(c, tx, 32, w - tx - 18, ctx)
        h = max(bottom + 16, 80)
        r, n = 12, 40
        back = [rrect(c, 0, 0, w - 1, h - 1, r, fill=self.bg, outline="")]
        for inset, t, width in ((4, 0.7, 1), (1, 0.0, 2)):       # glow line, then the bright edge
            x0, y0, x1, y1 = inset, inset, w - 1 - inset, h - 1 - inset
            span = (x1 - r) - (x0 + r)
            for k in range(n):
                cc = mix(mix(self.accent, self.PINK, k / (n - 1)), self.bg, t)
                for yy in (y0, y1):
                    back.append(c.create_line(x0 + r + span * k / n, yy, x0 + r + span * (k + 1) / n, yy,
                                              fill=cc, width=width))
            cl, cr = mix(self.accent, self.bg, t), mix(self.PINK, self.bg, t)
            back.append(c.create_line(x0, y0 + r, x0, y1 - r, fill=cl, width=width))
            back.append(c.create_line(x1, y0 + r, x1, y1 - r, fill=cr, width=width))
            d = 2 * r
            back.append(c.create_arc(x0, y0, x0 + d, y0 + d, start=90, extent=90, style="arc", outline=cl, width=width))
            back.append(c.create_arc(x0, y1 - d, x0 + d, y1, start=180, extent=90, style="arc", outline=cl, width=width))
            back.append(c.create_arc(x1 - d, y0, x1, y0 + d, start=0, extent=90, style="arc", outline=cr, width=width))
            back.append(c.create_arc(x1 - d, y1 - d, x1, y1, start=270, extent=90, style="arc", outline=cr, width=width))
        if ctx["move"]:
            back.append(rrect(c, 2, 2, w - 3, h - 3, r, fill="", outline="#ffffff", width=1))
        for it in reversed(back):
            c.tag_lower(it)
        self.items = {"glow": c.create_oval(0, 0, 0, 0, outline=mix(self.PINK, self.bg, 0.6), width=3),
                      "ring": c.create_oval(0, 0, 0, 0, outline="#ff7de0", width=2),
                      "core": c.create_oval(0, 0, 0, 0, fill=col, outline="", tags="scol_fill")}
        self.frame(c, ctx, 0.0, 0.0)
        return w, h

    def frame(self, c, ctx, phase, level):
        cx, cy, r, st = self.CX, self.CY, self.OR, ctx["state"]
        p = level * 4 if st == "speaking" else (1.2 * math.sin(phase * 4) if st != "idle" else 0)
        c.coords(self.items["ring"], cx - r - p, cy - r - p, cx + r + p, cy + r + p)
        g = r + 4 + p * 1.5
        c.coords(self.items["glow"], cx - g, cy - g, cx + g, cy + g)
        s = 5 + p
        c.coords(self.items["core"], cx - s, cy - s, cx + s, cy + s)


class Minimal(Look):
    key, width, alpha, animated = "minimal", 360, 0.96, False
    bg, fg, dim, accent = "#2b2d31", "#f1f3f4", "#a1a5ab", "#8ab4f8"
    body_font = (UI, 11)

    def color(self, ctx):
        return self.accent

    def draw(self, c, ctx):
        w = self.width
        c.create_oval(16, 17, 26, 27, fill=self.accent, outline="")
        c.create_text(36, 13, text="Jarvis", anchor="nw", fill=self.fg, font=(UI, 10, "bold"), tags="name")
        if ctx["word"]:
            c.create_text(c.bbox("name")[2] + 8, 13, text="·  " + ctx["word"].lower(), anchor="nw",
                          fill=self.dim, font=(UI, 10))
        bottom = self.text_column(c, 36, 34, w - 52, ctx)
        h = max(bottom + 12, 50)
        edge = self.accent if ctx["move"] else "#3a3c42"
        c.tag_lower(rrect(c, 0, 0, w - 1, h - 1, 10, fill=self.bg, outline=edge, width=2 if ctx["move"] else 1))
        return w, h


LOOKS = {cls.key: cls for cls in (ArcReactor, HoloGlass, Tactical, Waveform, Orbit, Neon, Minimal)}
LABELS = {"hud": "Arc Reactor (glowing orb)", "glass": "Holo Glass", "tactical": "Tactical",
          "waveform": "Waveform", "orbit": "Orbit", "neon": "Neon", "minimal": "Minimal"}


def get(key):
    return LOOKS.get(key, ArcReactor)()
