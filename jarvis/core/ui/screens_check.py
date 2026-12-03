"""The self-check's "Screens" part: pictures of every Settings page in every settings theme, and of every
pop-up look in each state, drawn on this PC (its fonts and display scale), plus a check for text that
is cut off. The friend then looks through a few pictures instead of clicking through every combination.

Pictures go to %APPDATA%/Jarvis/selfcheck/ (old ones are replaced). Nothing is sent anywhere.

Tk is not thread-safe, so the Settings part runs as small steps on the Tk thread (root.after), each
step one page or one scroll position; the window stays usable in between.
"""
import copy
import logging
import tkinter as tk

from PIL import Image, ImageDraw, ImageFilter

from .. import paths
from ..selfcheck import OK, PROBLEM, Result

log = logging.getLogger(__name__)

POPUP_STATES = [("listening", False), ("thinking", False), ("speaking", False), ("notice", False), ("idle", True)]
SAMPLE = {"user": "what's the weather like tomorrow?",
          "body": "Cloudy with sunny spells, sir. High of 14, and a 20 percent chance of rain after 4 pm."}
MAX_PAGE_PX = 5000            # a stitched page is never taller than this (keeps the pictures a sane size)
GAP, PAD = 24, 32             # spacing in the contact sheets
SHEET_BG = (30, 33, 36)
LABEL = (228, 230, 232)


def folder():
    """%APPDATA%/Jarvis/selfcheck, emptied of the last run's pictures."""
    f = paths.sub("selfcheck")
    for old in f.glob("*.png"):
        try:
            old.unlink()
        except OSError:
            pass
    return f


# ---------- pop-up looks (no Tk needed) ----------
def desktop_background(w, h) -> Image.Image:
    """A soft, busy-ish backdrop so see-through corners and glows can be judged (like a real desktop)."""
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        d.line([(0, y), (w, y)], fill=(int(40 + 60 * t), int(70 + 30 * (1 - t)), int(110 + 50 * t)))
    blobs = Image.new("RGB", (w, h), (0, 0, 0))
    bd = ImageDraw.Draw(blobs)
    for i in range(0, w, 260):
        bd.ellipse([i, (i * 37) % max(1, h - 120), i + 220, (i * 37) % max(1, h - 120) + 160],
                   fill=(200, 160, 90) if (i // 260) % 2 else (90, 200, 170))
    blobs = blobs.filter(ImageFilter.GaussianBlur(40))
    return Image.blend(img, blobs, 0.35)


def popup_images(key, k=1.0):
    """(state label, RGBA picture) for one look in each state."""
    from . import looks
    out = []
    for state, move in POPUP_STATES:
        look = looks.get(key)
        word = looks.WORDS.get("move" if move else state, "")
        ctx = {"state": state, "word": word, "move": move, "body_dim": state == "thinking",
               "user": "" if move or state == "notice" else SAMPLE["user"],
               "body": ("Drag me where you want me." if move else
                        "I've hit my limit, try again in a minute." if state == "notice" else
                        "" if state in ("listening", "thinking") else SAMPLE["body"])}
        look.render(ctx, k)
        out.append((word or state.upper(), look.compose(0.7, 0.6)))
    return out


def is_smooth(img: Image.Image) -> bool:
    """Anti-aliased edges have many partly see-through pixels; a jagged one has almost none."""
    alpha = img.getchannel("A").histogram()
    return sum(1 for a in range(1, 255) if alpha[a]) > 10


def popup_sheet(out_dir, k=1.0) -> tuple:
    """One picture: a row per look, a column per state. Returns (path, problems)."""
    from . import looks
    rows, problems = [], []
    for key in looks.LOOKS:
        imgs = popup_images(key, k)
        if not all(is_smooth(i) for _w, i in imgs):
            problems.append(f"the {looks.LABELS[key].split(' (')[0]} pop-up has jagged edges")
        rows.append((looks.LABELS[key], imgs))
    col_w = max(i.width for _l, imgs in rows for _w, i in imgs)
    row_hs = [max(i.height for _w, i in imgs) for _l, imgs in rows]
    head = int(28 * k)
    W = PAD * 2 + len(POPUP_STATES) * (col_w + GAP)
    H = PAD * 2 + sum(h + head + GAP for h in row_hs)
    sheet = desktop_background(W, H).convert("RGBA")
    d = ImageDraw.Draw(sheet)
    f = looks.font("ui_bold", 15 * k)
    y = PAD
    for (label, imgs), rh in zip(rows, row_hs):
        d.text((PAD, y), label, font=f, fill=(255, 255, 255))
        y += head
        for i, (word, img) in enumerate(imgs):
            sheet.alpha_composite(img, (PAD + i * (col_w + GAP), y))
        y += rh + GAP
    path = out_dir / "popup_looks.png"
    sheet.convert("RGB").save(path)
    return path, problems


# ---------- Settings pages (Tk) ----------
def _descendants(w):
    for c in w.winfo_children():
        yield c
        yield from _descendants(c)


def _scroll_frame(page):
    import customtkinter as ctk
    for w in _descendants(page):
        if isinstance(w, ctk.CTkScrollableFrame):
            return w
    return None


def _text_of(w) -> str:
    try:
        return str(w.cget("text"))
    except tk.TclError:
        return ""


def find_cut_off(page_name, page, canvas=None) -> list[str]:
    """Text that doesn't fit: a label or button whose text sticks out past its box, or past the right
    edge of the page's scroll area. Only visible widgets are looked at."""
    out = []
    right = (canvas.winfo_rootx() + canvas.winfo_width()) if canvas is not None else None
    for w in _descendants(page):
        if not isinstance(w, (tk.Label, tk.Button)) or not w.winfo_ismapped():
            continue
        text = _text_of(w).strip()
        if not text:
            continue
        x0, x1 = w.winfo_rootx(), w.winfo_rootx() + w.winfo_width()
        m = w.master
        clipped = w.winfo_reqwidth() > w.winfo_width() + 2
        if m is not None and m.winfo_ismapped():
            clipped = clipped or x1 > m.winfo_rootx() + m.winfo_width() + 2 or x0 < m.winfo_rootx() - 2
        if right is not None and x1 > right + 2:
            clipped = True
        if clipped:
            short = text if len(text) <= 40 else text[:37] + "..."
            out.append(f'{page_name}: "{short}"')
    return out


class SettingsShooter:
    """Steps (a generator) that open the Settings window in each theme, show each page, scroll through it,
    grab it from the screen and stitch the pieces. Each `yield` returns how many ms to wait."""

    def __init__(self, root, cfg, out_dir, grab=None):
        self.root, self.cfg, self.out_dir = root, cfg, out_dir
        self.grab = grab or _grab_screen
        self.cut_off: list[str] = []
        self.sheets: list = []
        self.pages_done = 0

    def steps(self):
        import customtkinter as ctk
        from . import settings_themes, settings_window as sw, style
        try:
            for theme in settings_themes.LABELS:
                c = copy.deepcopy(self.cfg)
                c["settings_theme"] = theme
                win = sw.SettingsWindow(self.root, c, {}, hidden=False)
                try:
                    win.win.geometry("+16+16")
                    win.win.attributes("-topmost", True)
                except tk.TclError:
                    pass
                yield 700                                    # first draw (customtkinter draws in after() calls)
                tiles = [("Whole window", self._window_shot(win))]
                for page in sw.PAGES:
                    win.show_page(page)
                    yield 250
                    img = yield from self._page_shot(win, f"{settings_themes.LABELS[theme]} > {page}")
                    tiles.append((page, img))
                    self.pages_done += 1
                win.close()
                path = self.out_dir / f"settings_{list(settings_themes.LABELS).index(theme) + 1:02d}_{theme}.png"
                contact_sheet(tiles, settings_themes.LABELS[theme]).save(path)
                self.sheets.append(path)
                yield 50
        finally:
            settings_themes.apply(self.cfg.get("settings_theme"))     # put the real colours back
            style.apply_theme(ctk)

    def _window_shot(self, win):
        w = win.win
        w.update_idletasks()
        return self.grab(w.winfo_rootx(), w.winfo_rooty(), w.winfo_width(), w.winfo_height())

    def _page_shot(self, win, page_name):
        page = win.pages[page_name.split(" > ")[-1]]
        sf = _scroll_frame(page)
        page.update_idletasks()
        px, py, pw = page.winfo_rootx(), page.winfo_rooty(), page.winfo_width()
        if sf is None:                                   # a page with nothing to scroll
            self.cut_off += find_cut_off(page_name, page)
            return self.grab(px, py, pw, page.winfo_height())
        canvas = sf._parent_canvas
        cx, cy = canvas.winfo_rootx(), canvas.winfo_rooty()
        cw, ch = canvas.winfo_width(), canvas.winfo_height()
        header = self.grab(px, py, pw, max(1, cy - py)) if cy > py else None
        canvas.yview_moveto(0)
        yield 120
        first, last = canvas.yview()
        content = int(round(ch / max(0.001, last - first)))      # the whole page's height in pixels
        total = max(ch, min(MAX_PAGE_PX, content))
        stitched = Image.new("RGB", (cw, total))
        offsets = list(range(0, max(1, total - ch), ch)) + [max(0, total - ch)]
        for off in dict.fromkeys(offsets):              # in order, no repeats
            canvas.yview_moveto(off / max(1, content))
            yield 160
            self.cut_off += find_cut_off(page_name, page, canvas)
            top = int(canvas.canvasy(0))                 # where it really scrolled to (it moves in steps)
            stitched.paste(self.grab(cx, cy, cw, ch), (0, min(top, total - ch)))
        canvas.yview_moveto(0)
        if header is None:
            return stitched
        out = Image.new("RGB", (max(header.width, cw), header.height + stitched.height), header.getpixel((2, 2)))
        out.paste(header, (0, 0))
        out.paste(stitched, (cx - px, header.height))
        return out


def _grab_screen(x, y, w, h) -> Image.Image:
    from PIL import ImageGrab
    return ImageGrab.grab(bbox=(x, y, x + max(1, w), y + max(1, h)), all_screens=True).convert("RGB")


def contact_sheet(tiles, title, cols=4) -> Image.Image:
    """Pictures side by side with a name above each, wrapping every `cols` pictures."""
    from .looks import font
    f_title, f = font("ui_bold", 26), font("ui_bold", 16)
    rows = [tiles[i:i + cols] for i in range(0, len(tiles), cols)]
    col_w = max(img.width for _n, img in tiles)
    row_hs = [max(img.height for _n, img in r) + 28 for r in rows]
    W = PAD * 2 + cols * col_w + (cols - 1) * GAP
    H = PAD * 2 + 44 + sum(row_hs) + GAP * (len(rows) - 1)
    sheet = Image.new("RGB", (W, H), SHEET_BG)
    d = ImageDraw.Draw(sheet)
    d.text((PAD, PAD), f"Settings window: {title}", font=f_title, fill=LABEL)
    y = PAD + 44
    for r, rh in zip(rows, row_hs):
        for i, (name, img) in enumerate(r):
            x = PAD + i * (col_w + GAP)
            d.text((x, y), name, font=f, fill=LABEL)
            sheet.paste(img, (x, y + 28))
        y += rh + GAP
    return sheet


# ---------- the whole Screens check ----------
def result_from(pages_done, n_themes, n_looks, cut_off, popup_problems) -> Result:
    problems = list(popup_problems)
    if cut_off:
        # "Theme > Page: text" -> one entry per page and text, with how many themes show it
        themes: dict = {}
        for c in dict.fromkeys(cut_off):
            theme, _, rest = c.partition(" > ")
            themes.setdefault(rest or theme, set()).add(theme)
        items = [f"{where} (in {len(t)} theme{'s' * (len(t) != 1)})" for where, t in themes.items()]
        problems.append(f"{len(items)} cut-off text{'s' * (len(items) != 1)}, e.g. " + "; ".join(items[:3]))
    drawn = (f"{pages_done // max(1, n_themes)} Settings pages in {n_themes} themes and "
             f"{n_looks} pop-up looks drawn")
    if problems:
        return Result("Screens", PROBLEM, drawn + ". " + " ".join(p[:1].upper() + p[1:] + "." for p in problems),
                      short="Some text is cut off" if cut_off else "A picture looks wrong",
                      fix='Click "See pictures" and tell the owner which ones look wrong.')
    return Result("Screens", OK, drawn + ", nothing cut off. Click See pictures to look them over")


def start(root, cfg, on_done, grab=None):
    """Run the Screens check on the Tk thread (root.after steps). on_done(Result) is called at the end."""
    from . import looks, settings_themes
    out = folder()
    k = 1.0
    try:
        k = max(1.0, min(3.0, root.winfo_fpixels("1i") / 96.0))
    except Exception:
        pass
    try:
        _path, popup_problems = popup_sheet(out, k)
    except Exception:
        log.exception("self-check: pop-up pictures failed")
        popup_problems = ["the pop-up pictures couldn't be drawn (details in the log)"]
    shooter = SettingsShooter(root, cfg, out, grab)
    gen = shooter.steps()

    def finish(res):
        try:
            on_done(res)
        except Exception:
            log.exception("self-check: on_done failed")

    def pump():
        try:
            wait = next(gen)
        except StopIteration:
            return finish(result_from(shooter.pages_done, len(settings_themes.LABELS), len(looks.LOOKS),
                                      shooter.cut_off, popup_problems))
        except Exception:
            log.exception("self-check: settings pictures failed")
            return finish(Result("Screens", PROBLEM, "Drawing the Settings pages failed. Details are in the log.",
                                 short="The check crashed", fix="Send your results to the owner."))
        root.after(wait, pump)
    root.after(10, pump)


def run_standalone(cfg) -> Result:
    """selfcheck.bat: a hidden Tk root just for the pictures; returns when they're done."""
    import customtkinter as ctk
    root = ctk.CTk()
    root.withdraw()
    box = {}

    def done(res):
        box["res"] = res
        root.after(10, root.quit)
    start(root, cfg, done)
    root.mainloop()
    try:
        root.destroy()
    except tk.TclError:
        pass
    return box.get("res") or Result("Screens", PROBLEM, "Drawing stopped early. Details are in the log.")


def open_folder():
    import os
    import subprocess
    import sys
    f = paths.sub("selfcheck")
    if sys.platform == "win32":
        os.startfile(f)                                   # noqa: S606 (our own folder)
    else:
        subprocess.Popen(["xdg-open", str(f)])
