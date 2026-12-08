"""Extra features guide: pick the features that are off by default, set each one up, then turn them on.

Screen 1 lists FEATURES in groups, each with a hover description and a hardware tag (any PC / graphics
card / internet). Features already on start ticked; unticking a simple one turns it off. Then one short screen per
feature being turned on, then a summary with "Save".

Two kinds of feature:
- simple ones set everything right here (`fields` + `turn_on`), for example the morning brief time;
- ones that need a sign-in or pairing (Spotify, Calendar, ClickUp, OBS, Linked PCs, custom wake word)
  change nothing here: their screen explains, and after "Save" the guide opens Settings on the page
  where they're finished (`settings_page`).

Nothing is saved until "Save". The rules are plain data and functions at the top so they're tested
without a screen. Hooks (dict or object, all optional): apply(cfg), open_settings(page), gpu_names().
"""
import copy
import logging
from dataclasses import dataclass, field

from .. import config
from . import style
from .settings_window import _Hooks
from .tooltip import tip

log = logging.getLogger(__name__)

# hardware tag: (short label, colour pair (light, dark) for the text, background pair)
HW_TAGS = {
    "any": ("Any PC", ("#13795a", "#6fe3b4"), ("#dff5ec", "#1d3a2f")),
    "gpu": ("Graphics card", ("#9a5a00", "#f0b35b"), ("#fcefd9", "#4a3311")),
    "net": ("Internet", ("#0f6c93", "#7fd3f5"), ("#dcf0f9", "#1d3442")),
}


@dataclass
class Field:
    key: str                      # cfg key it sets
    kind: str                     # "entry" | "switch"
    caption: str
    tip: str = ""


@dataclass
class Feature:
    key: str
    group: str
    name: str
    short: str                    # one line on the pick list
    tip: str                      # hover description
    hw: str                       # key of HW_TAGS
    hw_text: str                  # the full "Hardware: ..." line
    about: str                    # the feature's own screen
    sets: dict = field(default_factory=dict)       # cfg values "Save" writes
    fields: list = field(default_factory=list)     # things to fill in on its screen
    settings_page: str = ""       # finished in Settings (sign-in, pairing): nothing is changed here
    note: str = ""                # extra line (privacy, restart, download size)
    off: dict = field(default_factory=dict)        # cfg values that turn it off again (simple features)
    on_check: object = None       # settings_page features: fn(cfg) -> bool, is it set up already?

    def is_on(self, cfg) -> bool:
        if self.on_check is not None:
            try:
                return bool(self.on_check(cfg))
            except Exception:
                log.exception("could not tell whether %s is on", self.key)
                return False
        return bool(self.sets) and all(cfg.get(k) == v for k, v in self.sets.items())


ANY = "Hardware: any PC, no graphics card needed."


def _spotify_on(_cfg):
    from jarvis.pc import spotify
    return bool(spotify.get_refresh_token())


def _local_brain_on(cfg):
    from jarvis.core import local_brain
    return local_brain.is_set_up(cfg)


def _obs_on(_cfg):
    from jarvis.pc import obs_clip
    return bool(obs_clip.get_password())
FEATURES = [
    Feature("morning_brief", "Everyday", "Morning brief", "weather and your day, at a set time",
            "Each morning, at the time you pick, I greet you with the weather for your home city, plus today's "
            "Google Calendar events and ClickUp tasks if you've set those up.",
            "any", ANY, "Every morning I'll greet you with the weather and what's on today.",
            sets={"morning_brief": True}, off={"morning_brief": False},
            fields=[Field("morning_brief_time", "entry", "Time (for example 07:30)",
                          "24-hour time like 07:30, or 7:30 am."),
                    Field("home_city", "entry", "Home city (for the weather)",
                          "The city whose weather I read out.")]),
    Feature("remember_chats", "Everyday", "Remember our chats", "pick up where we left off",
            "When I start, I re-read a short summary of your last few conversations so you can follow up "
            "(\"what was that game you mentioned yesterday?\").",
            "any", ANY, "I'll remember the gist of our recent conversations, even after a restart.",
            sets={"history_mode": "remember"}, off={"history_mode": "session"},
            note="This sends a short summary of recent chats to your AI service with each question. "
                 "\"Clear history\" in Settings > Memory & privacy deletes it."),
    Feature("learn_about_me", "Everyday", "Learn about me", "remember facts you mention",
            "I note lasting facts from what you say (your games, people, what you like) and use them later. "
            "Only your own words, never screen or web text. Say \"off the record\" to keep something out.",
            "any", ANY, "I'll quietly remember lasting facts you tell me, so you don't have to repeat them.",
            sets={"learn_about_me": True}, off={"learn_about_me": False},
            note="See, change or delete every fact in Settings > Memory & privacy."),
    Feature("spotify", "Everyday", "Spotify", "play songs and playlists by voice",
            "Play, pause and pick songs, artists or your playlists by voice, and set Spotify's own volume. "
            "Needs Spotify Premium and a one-time sign-in.",
            "net", "Hardware: any PC. Needs Spotify Premium and an internet connection.",
            "Ask me to play any song, artist or playlist.", settings_page="Integrations", on_check=_spotify_on,
            note="Signing in happens in Settings > Integrations. I'll open it for you after you click Save."),
    Feature("better_hearing", "Gaming", "Better hearing", "sharper speech-to-text on your graphics card",
            "Uses your graphics card to run a bigger speech model, so I mishear you less. Works with AMD, "
            "Intel and NVIDIA cards (no CUDA needed).",
            "gpu", "Hardware: a graphics card with DirectX 12 and about 2 GB of free video memory. "
                   "AMD, Intel or NVIDIA (no CUDA needed).",
            "I'll use your graphics card to understand you better.",
            sets={"stt_gpu": True}, off={"stt_gpu": False},
            note="The first time downloads about 2 GB. Restart Jarvis after turning it on. Leave it off on a "
                 "laptop on battery, or if games stutter while you talk."),
    Feature("local_brain", "Gaming", "Local backup brain", "keeps answering when you run out or go offline",
            "Downloads a free AI that runs on this PC. I only use it when the online AIs run out of free "
            "requests or the internet is down, so I never have to say \"I've hit my limit\".",
            "gpu", "Hardware: best with a graphics card with 6 GB or more of video memory (NVIDIA, or AMD Radeon "
                   "RX 6800 or newer). Without one it runs on the processor, slowly, and needs 8 GB of RAM.",
            "I'll keep answering even when the online AIs run out.", settings_page="AI",
            on_check=lambda c: _local_brain_on(c),
            note="Click \"Set up local brain\" in Settings > AI. It shows how fast it will be on this PC first, "
                 "then downloads 3-7 GB by itself."),
    Feature("clip_that", "Gaming", "\"Clip that\"", "save a replay in OBS by voice",
            "Say \"Jarvis, clip that\" to save the last stretch of gameplay as a video, using OBS's Replay "
            "Buffer. Needs OBS Studio with its WebSocket turned on.",
            "any", "Hardware: any PC that runs OBS. OBS records with your graphics card's video encoder if it "
                   "has one, otherwise with the processor.",
            "Save the last few minutes of gameplay with your voice.", settings_page="Integrations",
            on_check=_obs_on,
            note="Connecting OBS happens in Settings > Integrations. I'll open it for you after you click Save."),
    Feature("calendar", "Personal", "Google Calendar", "your events, and a heads-up before them",
            "Ask what's on today, add events by voice, and get a spoken heads-up before meetings. Needs a "
            "one-time Google sign-in (Settings walks you through it).",
            "net", "Hardware: any PC with an internet connection.",
            "Ask about your day and get reminded before events.", settings_page="Integrations",
            on_check=lambda c: c.get("calendar_enabled"),
            note="Connecting Google happens in Settings > Integrations. I'll open it for you after you click Save."),
    Feature("clickup", "Personal", "ClickUp", "list and add tasks, heads-up before they're due",
            "List your ClickUp tasks, add new ones by voice and hear a heads-up before they're due. Needs "
            "your personal ClickUp token.",
            "net", "Hardware: any PC with an internet connection.",
            "Keep on top of your ClickUp tasks by voice.", settings_page="Integrations",
            on_check=lambda c: c.get("clickup_enabled"),
            note="Pasting your ClickUp token happens in Settings > Integrations. I'll open it after you click Save."),
    Feature("linked_pcs", "Advanced", "Linked PCs", "talk to Jarvis on your other PC",
            "Pair two PCs at home running Jarvis so one can ask the other to do things (\"open Spotify on "
            "the laptop\"). Both PCs must be on the same home network.",
            "any", "Hardware: two PCs on the same home network. No graphics card needed.",
            "Control Jarvis on another PC in your home.", settings_page="Linked PCs",
            on_check=lambda c: c.get("link_enabled"),
            note="Linking happens in Settings > Linked PCs. I'll open it for you after you click Save."),
    Feature("live_voice", "Advanced", "Live voice (experimental)", "talk back and forth like a phone call",
            "Your voice goes straight to Google Gemini and it answers in real time. Needs a Google Gemini "
            "key, works best with headphones, and uses more of your free requests. If it fails I go back to "
            "normal mode.",
            "net", "Hardware: none. Runs on Google's computers and needs a steady internet connection.",
            "A more natural, real-time conversation.", sets={"live_mode": True}, off={"live_mode": False},
            note="Needs a Google Gemini key. Experimental: it may cut out with speakers (use headphones)."),
    Feature("custom_wake_word", "Advanced", "Custom wake word", "wake me with your own phrase",
            "Make your own wake phrase instead of \"Hey Jarvis\". Type it, say it 20 times, and I train it on "
            "this PC by myself and switch to it when it's ready.",
            "any", "Hardware: trains on the processor (no graphics card needed), about 1 to 2 hours. "
                   "The first time it downloads about 20 GB.",
            "Wake me with a phrase of your own.", settings_page="Voice",
            on_check=lambda c: (c.get("wake_model") or "hey_jarvis") != "hey_jarvis",
            note="Click \"Make my own wake word...\" in Settings > Voice. I'll open it for you after you click Save."),
    Feature("jamaican_voice", "Advanced", "Jamaican voice", "light Patois, with a Jamaican voice",
            "Switches my personality to Jamaican (light Patois on screen) and my voice to Meta's Jamaican "
            "voice, which runs on this PC.",
            "any", "Hardware: runs on the processor (CPU), no graphics card needed.",
            "I'll talk with a Jamaican voice and a bit of Patois.",
            sets={"personality": "jamaican", "tts_voice": "jamaican"},
            off={"personality": "butler", "tts_voice": config.DEFAULTS["tts_voice"]},
            note="The first time downloads about 115 MB. Non-commercial voice model (fine for Jarvis)."),
]
BY_KEY = {f.key: f for f in FEATURES}
GROUPS = list(dict.fromkeys(f.group for f in FEATURES))


def problem(feature: Feature, values: dict) -> str | None:
    """What's wrong with what the person typed on a feature's screen, or None."""
    if feature.key == "morning_brief":
        from jarvis.pc.timers import parse_clock
        if not parse_clock(str(values.get("morning_brief_time", "")).strip()):
            return "Type a time like 07:30 or 7:30 am."
    return None


def apply_features(cfg: dict, picked: list, values: dict, turn_off=()) -> tuple[dict, list]:
    """New cfg with the picked features turned on (and `turn_off` ones off), and the Settings pages still to
    finish. cfg is unchanged. values: {cfg key: typed value} from the features' screens."""
    out = copy.deepcopy(cfg)
    for key in turn_off:
        out.update(BY_KEY[key].off)
    pages = []
    for key in picked:
        f = BY_KEY[key]
        out.update(f.sets)
        for fl in f.fields:
            if fl.key in values:
                v = values[fl.key]
                if fl.key == "morning_brief_time":
                    from jarvis.pc.timers import parse_clock
                    hm = parse_clock(str(v).strip())
                    if hm:
                        out[fl.key] = f"{hm[0]:02d}:{hm[1]:02d}"
                    continue
                out[fl.key] = v.strip() if isinstance(v, str) else v
        if f.settings_page and f.settings_page not in pages:
            pages.append(f.settings_page)
    return out, pages


def gpu_verdict(names: list) -> str:
    """Plain words about the graphics cards Windows reports, for "Better hearing"."""
    if not names:
        return "I couldn't find a graphics card, so this may not work here."
    good = [n for n in names if any(w in n.lower() for w in ("radeon", "amd", "nvidia", "geforce", "rtx",
                                                               "quadro", "arc"))]
    if good:
        return f"Found {good[0]}. This should work."
    return f"Found {names[0]}. That's a built-in graphics chip, so it may be slow or not work."


def windows_gpu_names() -> list:
    """Graphics card names from Windows (empty elsewhere or on failure)."""
    import subprocess
    import sys
    if sys.platform != "win32":
        return []
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "(Get-CimInstance Win32_VideoController).Name"], capture_output=True, text=True,
                             timeout=10, creationflags=0x08000000)     # CREATE_NO_WINDOW
        return [line.strip() for line in out.stdout.splitlines() if line.strip()]
    except Exception:
        log.exception("could not list graphics cards")
        return []


class ExtrasGuide:
    """ExtrasGuide(root_or_None, cfg, hooks). Screen 0 = pick list, 1..n = picked features, n+1 = summary."""

    W, H = 620, 560

    def __init__(self, root, cfg, hooks=None, *, hidden=False):
        import customtkinter as ctk
        self.ctk, self.cfg, self.h = ctk, copy.deepcopy(cfg), _Hooks(hooks)
        style.use_palette(None)
        style.apply_theme(ctk)
        self.win = ctk.CTkToplevel(root) if root is not None else ctk.CTk()
        self.win.title("Jarvis extra features")
        self.win.geometry(f"{self.W}x{self.H}")
        self.win.resizable(False, False)
        self.pick_vars = {}
        self.values = {}                 # cfg key -> tk variable for the features' fields
        self.picked: list = []           # features to turn on (one screen each)
        self.turning_off: list = []
        self.was_on: set = set()         # on when the guide opened
        self.status_labels: dict = {}
        self.screen = 0
        self.done = False
        self._build()
        self.show(0)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        if hidden:
            self.win.withdraw()

    # ---- helpers
    def _font(self, size=None, bold=False):
        return style.font(self.ctk, size, bold)

    def _text(self, parent, text, size=None, bold=False, muted=False, color=None, wrap=560, **pack):
        lab = self.ctk.CTkLabel(parent, text=text, anchor="w", justify="left", wraplength=wrap,
                                font=self._font(size, bold),
                                text_color=color or (style.MUTED if muted else style.TEXT))
        lab.pack(fill="x", **({"pady": (0, 6)} | pack))
        return lab

    def _tag(self, parent, hw, text=None, wrap=0):
        label, fg, bg = HW_TAGS[hw]
        return self.ctk.CTkLabel(parent, text=f"  {text or label}  ", fg_color=bg, text_color=fg, corner_radius=9,
                                 height=20, font=self._font(11, bold=True), wraplength=wrap, justify="left")

    # ---- build
    def _build(self):
        ctk = self.ctk
        foot = ctk.CTkFrame(self.win, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=26, pady=(6, 16))
        self.back_btn = ctk.CTkButton(foot, text="Back", width=90, height=32, command=self.back, **style.SECONDARY)
        self.not_now = ctk.CTkButton(foot, text="Not now", width=90, height=32, fg_color="transparent",
                                     hover_color=style.HOVER_BG, text_color=style.MUTED, command=self.close)
        tip(self.not_now, "Close without changing anything. Find this guide again in Settings > General.")
        self.next_btn = ctk.CTkButton(foot, text="Next", width=120, height=32, font=self._font(bold=True),
                                      command=self.next)
        self.next_btn.pack(side="right")
        self.skip_btn = ctk.CTkButton(foot, text="Skip this one", width=110, height=32, command=self.skip,
                                      **style.SECONDARY)
        tip(self.skip_btn, "Leave this feature off and go to the next one.")
        self.problem_lab = ctk.CTkLabel(foot, text="", text_color=style.WARNING, wraplength=220, justify="right")
        head = ctk.CTkFrame(self.win, fg_color="transparent")
        head.pack(fill="x", padx=26, pady=(16, 4))
        self.dots = []
        for _ in range(4):
            d = ctk.CTkFrame(head, width=26, height=5, corner_radius=3, fg_color=style.MENU_BUTTON)
            d.pack(side="left", padx=(0, 7))
            self.dots.append(d)
        self.where = ctk.CTkLabel(head, text="", text_color=style.MUTED, font=self._font(style.HINT_SIZE))
        self.where.pack(side="left", padx=6)
        self.body = ctk.CTkFrame(self.win, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=26)
        self.pick_page = ctk.CTkFrame(self.body, fg_color="transparent")
        self._build_picks(self.pick_page)
        self.page = None

    def _build_picks(self, p):
        ctk = self.ctk
        self._text(p, "What else can I do for you?", size=style.TITLE_SIZE, bold=True)
        self._text(p, "Ticked ones are on now. Tick more and I'll set each one up with you, or untick one to "
                      "turn it off. Hover over one to learn more.", muted=True)
        lst = ctk.CTkScrollableFrame(p, fg_color="transparent")
        lst.pack(fill="both", expand=True)
        for group in GROUPS:
            ctk.CTkLabel(lst, text=group.upper(), anchor="w", text_color=style.ACCENT_TEXT,
                         font=self._font(style.SECTION_SIZE, bold=True)).pack(fill="x", pady=(8, 3))
            for f in (f for f in FEATURES if f.group == group):
                row = ctk.CTkFrame(lst, fg_color=style.CARD_BG, corner_radius=8)
                row.pack(fill="x", pady=2, padx=(0, 6))
                on = f.is_on(self.cfg)
                if on:
                    self.was_on.add(f.key)
                locked = on and bool(f.settings_page)      # set up in Settings: turned off there, not here
                v = ctk.BooleanVar(value=on)
                self.pick_vars[f.key] = v
                box = ctk.CTkCheckBox(row, text="", variable=v, width=22, checkbox_width=18, checkbox_height=18,
                                      command=self._count, state="disabled" if locked else "normal")
                box.pack(side="left", padx=(10, 4), pady=7)
                name = ctk.CTkLabel(row, text=f.name, font=self._font(bold=True), anchor="w")
                name.pack(side="left")
                status = (f"on (change it in Settings > {f.settings_page})" if locked else "on" if on else f.short)
                short = ctk.CTkLabel(row, text=status, anchor="w", font=self._font(style.HINT_SIZE),
                                     text_color=("#13865e", "#3cebaa") if on else style.MUTED)
                short.pack(side="left", padx=8)
                self.status_labels[f.key] = short
                self._tag(row, f.hw).pack(side="right", padx=10)
                # One description for the whole row (it covers the name, the checkbox and the tag too).
                tip(row, f"{f.tip}\n\n{f.hw_text}")
                if not locked:
                    for w in (row, name, short):
                        w.bind("<Button-1>", lambda _e, var=v: (var.set(not var.get()), self._count()), add="+")

    def changes(self) -> tuple[list, list]:
        """(features to turn on, features to turn off), from the ticks on the pick list."""
        ticked = {k for k, v in self.pick_vars.items() if v.get()}
        on = [f.key for f in FEATURES if f.key in ticked and f.key not in self.was_on]
        off = [f.key for f in FEATURES if f.key in self.was_on and f.key not in ticked and not f.settings_page]
        return on, off

    def _count(self):
        if self.screen == 0:
            on, off = self.changes()
            for key in self.was_on:
                lab, f = self.status_labels.get(key), BY_KEY[key]
                if lab is not None and not f.settings_page:
                    going = key in off
                    lab.configure(text="turning off" if going else "on",
                                  text_color=style.WARNING if going else ("#13865e", "#3cebaa"))
            n = len(on) + len(off)
            self.next_btn.configure(text=f"Next ({n} change{'s' if n != 1 else ''})" if n else "Next")

    def _feature_page(self, f: Feature):
        ctk = self.ctk
        p = ctk.CTkFrame(self.body, fg_color="transparent")
        self._text(p, f.name, size=style.TITLE_SIZE, bold=True)
        self._text(p, f.about, muted=True)
        hw = ctk.CTkFrame(p, fg_color="transparent")
        hw.pack(fill="x", pady=(0, 8))
        self._tag(hw, f.hw).pack(side="left", anchor="n", pady=1)
        ctk.CTkLabel(hw, text=f.hw_text, anchor="w", justify="left", wraplength=420, text_color=HW_TAGS[f.hw][1],
                     font=self._font(style.HINT_SIZE)).pack(side="left", padx=8, fill="x")
        if f.fields:
            box = ctk.CTkFrame(p, fg_color=style.CARD_BG)
            box.pack(fill="x", pady=(0, 8))
            inner = ctk.CTkFrame(box, fg_color="transparent")
            inner.pack(fill="x", padx=14, pady=10)
            for fl in f.fields:
                row = ctk.CTkFrame(inner, fg_color="transparent")
                row.pack(fill="x", pady=3)
                lab = ctk.CTkLabel(row, text=fl.caption, anchor="w")
                lab.pack(side="left")
                if fl.tip:
                    tip(lab, fl.tip)
                if fl.key not in self.values:
                    default = self.cfg.get(fl.key, "")
                    self.values[fl.key] = ctk.StringVar(value=str(default if default is not None else ""))
                ctk.CTkEntry(row, textvariable=self.values[fl.key], width=200).pack(side="right")
        if f.key == "better_hearing" and self.h.get("gpu_names"):
            row = ctk.CTkFrame(p, fg_color="transparent")
            row.pack(fill="x", pady=(0, 8))
            result = ctk.CTkLabel(row, text="", anchor="w")

            def check():
                result.configure(text="Checking...")
                names = self.h.call("gpu_names", default=[]) or []
                result.configure(text=gpu_verdict(names))
            btn = ctk.CTkButton(row, text="Check my PC", width=120, command=check, **style.SECONDARY)
            btn.pack(side="left")
            tip(btn, "Looks up which graphics card Windows reports. It can't test video memory, so it's a "
                     "good guess, not a promise.")
            result.pack(side="left", padx=10)
        if f.note:
            self._text(p, f.note, size=style.HINT_SIZE, color=style.WARNING if f.hw == "gpu" else style.MUTED)
        return p

    def _summary_page(self):
        ctk = self.ctk
        p = ctk.CTkFrame(self.body, fg_color="transparent")
        self._text(p, "All set", size=style.TITLE_SIZE, bold=True)
        if not self.picked and not self.turning_off:
            self._text(p, "You skipped everything, so nothing changes. You can come back any time from "
                          "Settings > General.", muted=True)
            return p
        self._text(p, "Here's what will change. Click Save to do it.", muted=True)
        box = ctk.CTkFrame(p, fg_color=style.CARD_BG)
        box.pack(fill="x", pady=(0, 8))
        inner = ctk.CTkFrame(box, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=8)
        for key in self.picked:
            f = BY_KEY[key]
            row = ctk.CTkFrame(inner, fg_color="transparent")
            row.pack(fill="x", pady=3)
            line = f.name
            if key == "morning_brief" and "morning_brief_time" in self.values:
                line += f" at {self.values['morning_brief_time'].get().strip()}"
            if f.settings_page:
                line += f"  (finish in Settings > {f.settings_page})"
            ctk.CTkLabel(row, text="✓", text_color=("#13865e", "#3cebaa")).pack(side="left", padx=(0, 8))
            lab = ctk.CTkLabel(row, text=line, anchor="w")
            lab.pack(side="left")
            tip(lab, f.tip)
            self._tag(row, f.hw).pack(side="right")
        for key in self.turning_off:
            f = BY_KEY[key]
            row = ctk.CTkFrame(inner, fg_color="transparent")
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text="\u2715", text_color=style.MUTED).pack(side="left", padx=(0, 8))
            ctk.CTkLabel(row, text=f"{f.name}  (turning off)", anchor="w", text_color=style.MUTED).pack(side="left")
        self._text(p, "Change any of these later in Settings. Find this guide again in Settings > General.",
                   size=style.HINT_SIZE, muted=True)
        return p

    # ---- moving
    def show(self, n):
        if self.page is not None:
            self.page.pack_forget()
            if self.page is not self.pick_page:
                self.page.destroy()
        self.screen = n
        last = len(self.picked) + 1
        if n == 0:
            self.page = self.pick_page
            where, dots = "Pick features", 1
        elif n < last:
            f = BY_KEY[self.picked[n - 1]]
            self.page = self._feature_page(f)
            where, dots = f"{n} of {len(self.picked)}: {f.name}", 2 if n == 1 else 3
        else:
            self.page = self._summary_page()
            where, dots = "Done", 4
        self.page.pack(fill="both", expand=True)
        self.where.configure(text=where)
        for i, d in enumerate(self.dots, 1):
            d.configure(fg_color=style.ACCENT if i <= dots else style.MENU_BUTTON)
        self.problem_lab.configure(text="")
        for w in (self.back_btn, self.not_now, self.skip_btn, self.problem_lab):
            w.pack_forget()
        (self.not_now if n == 0 else self.back_btn).pack(side="left")
        if 0 < n < last:
            self.skip_btn.pack(side="right", padx=(0, 10))
        self.problem_lab.pack(side="right", padx=8)
        if n == 0:
            self._count()
        else:
            self.next_btn.configure(text="Save" if n == last and (self.picked or self.turning_off) else
                                    "Close" if n == last else "Next")

    def next(self):
        if self.screen == 0:
            self.picked, self.turning_off = self.changes()
            if not self.picked and not self.turning_off:
                self.problem_lab.configure(text="Nothing changed. Tick or untick one, or click Not now.")
                return
            return self.show(1)
        if self.screen <= len(self.picked):
            f = BY_KEY[self.picked[self.screen - 1]]
            msg = problem(f, {k: v.get() for k, v in self.values.items()})
            if msg:
                return self.problem_lab.configure(text=msg)
            return self.show(self.screen + 1)
        self.finish()

    def skip(self):
        if 0 < self.screen <= len(self.picked):
            self.picked.pop(self.screen - 1)
            self.show(self.screen)        # the next feature slid into this slot (or the summary)

    def back(self):
        if self.screen > 0:
            self.show(self.screen - 1)

    def finish(self):
        if not self.picked and not self.turning_off:
            return self.close()
        cfg, pages = apply_features(self.cfg, self.picked, {k: v.get() for k, v in self.values.items()},
                                    self.turning_off)
        config.save(cfg)
        self.cfg, self.done = cfg, True
        self.h.call("apply", cfg)
        self.close()
        if pages:
            self.h.call("open_settings", pages[0])

    def close(self):
        try:
            self.win.destroy()
        except Exception:
            pass

    def present(self):
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()
