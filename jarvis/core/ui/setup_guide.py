"""First-time setup guide: a small 4-step window that opens when Jarvis starts with no AI key.

1. What to call you, personality, how replies appear
2. The AI: Google Gemini by default (free key), or "Use a different AI instead" (OpenAI, Claude, Groq,
   OpenRouter, Mistral, Ollama). Gemini is not required.
3. The microphone, a live level bar and a "Hey Jarvis" test
4. Home city and start with Windows, then "Hey Jarvis, what time is it?"

"Set up later" closes it and opens Settings, like before. Finish saves to config.json (keys go to
the Windows Credential Manager through secrets.py) and hands the new cfg to the app's `apply` hook.

The decisions (what gets saved, what each step needs) are plain functions at the top, tested without
a screen. `hooks` is a dict or object with optional callables, like SettingsWindow's:
    test_key(key) -> (ok, message)     Gemini key test
    test_wake(report) -> None          10 s wake test; the app calls report(text) with the outcome
    mic_level() -> float 0..1
    use_mic(name) -> None              listen on this mic now (saved at Finish)
    apply(cfg) -> None                 after Finish saved the cfg
    open_settings() -> None            "Set up later"
    open_extras() -> None              after Finish, if "Show me the extra features next" is on
"""
import copy
import logging
import threading

from .. import config, providers, secrets
from . import style
from .tooltip import tip
from .settings_window import DEFAULT_DEVICE, PERSONALITY_LABELS, REPLY_LABELS, _Hooks

log = logging.getLogger(__name__)

GEMINI = "gemini"
GEMINI_KEY_URL = "https://aistudio.google.com/apikey"
# The other AIs the guide offers (Settings > AI providers has these plus any OpenAI-compatible URL).
OTHER_AIS = ("openai", "anthropic", "groq", "openrouter", "mistral", "ollama")
AI_NOTES = {
    "ollama": "Runs the AI on this PC. Needs a strong PC with plenty of RAM; a graphics card (AMD or NVIDIA) "
              "makes it much faster. Install Ollama and download a model first.",
}
OTHER_NOTE = ("Web search answers and \"listen to this\" need Google Gemini. "
              "You can add it later in Settings > AI providers.")
STEPS = 4
# Hover descriptions, by the caption or button text they explain.
TIPS = {
    "What should I call you?": "How I address you, for example sir, ma'am or your name.",
    "My personality": "Changes my tone only, never what I can do. Butler is polite with dry wit, Casual friend "
                      "is relaxed, Straight to the point keeps it short, Jamaican speaks light Patois.",
    "How I reply": "Spoken: I talk. On-screen text: a small panel shows my answer. Both: I talk and show it.",
    "AI service": "The company whose AI answers your questions. You pay them (or use their free tier) with "
                  "your own key.",
    "Model": "Which of that service's AI models I use. Click Test to list them. Smaller or \"mini\" models "
             "answer faster and cost less.",
    "get_key": "Opens the service's website in your browser, where you sign in and create a key. Copy it "
               "and paste it in the box below.",
    "key": "Your key is like a password for the AI service. It's saved in Windows Credential Manager, "
           "never in a plain file, and never sent anywhere except that service.",
    "Test": "Checks the key with the service right now. It doesn't use up any of your free requests.",
    "switch": "Gemini isn't required. Pick OpenAI, Claude, Groq, OpenRouter, Mistral or Ollama instead. "
              "You can add more later in Settings > AI providers.",
    "Microphone": "The only device I listen to. Game sound, music and Discord on other devices can't wake me.",
    "Speak to test": "This bar moves when the mic hears you. If it stays still, pick another mic.",
    "wake": "Say \"Hey Jarvis\" within 10 seconds. I show how well I heard it. If the score is too low, "
            "move closer or raise the sensitivity later in Settings > Voice.",
    "Home city (for the weather)": "Used when you ask about the weather without naming a place.",
    "Start Jarvis when Windows starts": "I start quietly in the tray when you sign in to Windows.",
    "Show me the extra features next": "After Finish, a short list of optional features (morning brief, "
                                       "Spotify, better hearing and more) to turn on if you want them.",
    "later": "Close this guide and open the full Settings window instead. The guide comes back next time "
             "if no AI key is saved.",
}


def ai_label(key: str) -> str:
    return "Google Gemini" if key == GEMINI else providers.PRESETS[key]["name"]


def needs_key(ai: str) -> bool:
    return ai == GEMINI or not providers.PRESETS[ai].get("no_key")


def step_problem(step: int, ch: dict) -> str | None:
    """What stops the guide moving on from `step` (1-4), in plain words, or None."""
    if step == 1 and not str(ch.get("user_title", "")).strip():
        return "Type what I should call you (for example sir, or your name)."
    if step == 2:
        ai = ch.get("ai", GEMINI)
        key = secrets.clean_key(ch.get("key", ""))
        if ai == GEMINI and not secrets.looks_like_key(key):
            return "Paste your Gemini key first (click \"Get a free key\" if you don't have one)."
        if ai != GEMINI:
            if needs_key(ai) and not key:
                return f"Paste your {ai_label(ai)} key first."
            if not str(ch.get("model", "")).strip():
                return "Click Test, then pick a model."
    return None


def apply_choices(cfg: dict, ch: dict) -> tuple[dict, str]:
    """New cfg with the guide's choices, and the provider id whose key to save. `cfg` is not changed."""
    out = copy.deepcopy(cfg)
    for k in ("user_title", "home_city"):
        if k in ch:
            out[k] = str(ch[k]).strip()
    if ch.get("personality") in PERSONALITY_LABELS:
        out["personality"] = ch["personality"]
    if ch.get("reply_mode") in REPLY_LABELS:
        out["reply_mode"] = ch["reply_mode"]
    if "mic_device" in ch:
        out["mic_device"] = "" if ch["mic_device"] in ("", DEFAULT_DEVICE) else ch["mic_device"]
    if "start_with_windows" in ch:
        out["start_with_windows"] = bool(ch["start_with_windows"])
    plist = [dict(e) for e in out.get("providers") or [dict(providers.GEMINI_ENTRY)]]
    if not any(e.get("kind") == GEMINI for e in plist):
        plist.append(dict(providers.GEMINI_ENTRY))
    ai = ch.get("ai", GEMINI)
    if ai == GEMINI:
        gem = next(e for e in plist if e.get("kind") == GEMINI)
        gem["enabled"] = True
        plist = [gem] + [e for e in plist if e is not gem]          # Gemini first
        pid = GEMINI
    else:
        entry = next((e for e in plist if e.get("preset") == ai), None)
        if entry is None:
            entry = providers.new_entry(ai, {e["id"] for e in plist})
        entry["enabled"] = True
        model = str(ch.get("model", "")).strip()
        entry["models"] = [model] + [m for m in entry.get("models") or [] if m != model]
        plist = [entry] + [e for e in plist if e is not entry]      # the chosen AI first; Gemini stays as a
        pid = entry["id"]                                           # spare, skipped while it has no key
    out["providers"] = plist
    return out, pid


class SetupGuide:
    """SetupGuide(root_or_None, cfg, hooks). .win is the window; .ch holds the answers so far."""

    W, H = 600, 470

    def __init__(self, root, cfg, hooks=None, *, hidden=False):
        import customtkinter as ctk
        self.ctk, self.cfg, self.h = ctk, copy.deepcopy(cfg), _Hooks(hooks)
        style.use_palette(None)                 # the normal Jarvis colours, whatever theme Settings uses
        style.apply_theme(ctk)
        self.win = ctk.CTkToplevel(root) if root is not None else ctk.CTk()
        self.win.title("Welcome to Jarvis")
        self.win.geometry(f"{self.W}x{self.H}")
        self.win.resizable(False, False)
        self.ch = {"ai": GEMINI, "key": "", "model": ""}
        self.step, self.done, self._meter_job = 1, False, None
        self._models: list[str] = []
        self._build()
        self.show_step(1)
        self.win.protocol("WM_DELETE_WINDOW", self.later)
        if hidden:
            self.win.withdraw()

    # ---- small helpers
    def _font(self, size=None, bold=False):
        return style.font(self.ctk, size, bold)

    def _text(self, parent, text, size=None, bold=False, muted=False, wrap=540, **pack):
        lab = self.ctk.CTkLabel(parent, text=text, anchor="w", justify="left", wraplength=wrap,
                                font=self._font(size, bold), text_color=style.MUTED if muted else style.TEXT)
        lab.pack(fill="x", **({"pady": (0, 6)} | pack))
        return lab

    def _box(self, parent):
        box = self.ctk.CTkFrame(parent, fg_color=style.CARD_BG)
        box.pack(fill="x", pady=(4, 8))
        inner = self.ctk.CTkFrame(box, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=10)
        return inner

    def _row(self, parent, caption=None):
        row = self.ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=3)
        if caption:
            lab = self.ctk.CTkLabel(row, text=caption, anchor="w")
            lab.pack(side="left")
            if caption in TIPS:
                tip(lab, TIPS[caption])
        return row

    # ---- build
    def _build(self):
        ctk = self.ctk
        foot = ctk.CTkFrame(self.win, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=26, pady=(6, 18))
        self.back_btn = ctk.CTkButton(foot, text="Back", width=90, height=32, command=self.back, **style.SECONDARY)
        self.later_btn = ctk.CTkButton(foot, text="Set up later", width=110, height=32, fg_color="transparent",
                                       hover_color=style.HOVER_BG, text_color=style.MUTED, command=self.later)
        tip(self.later_btn, TIPS["later"])
        self.next_btn = ctk.CTkButton(foot, text="Next", width=96, height=32, font=self._font(bold=True),
                                      command=self.next)
        self.next_btn.pack(side="right")
        self.problem = ctk.CTkLabel(foot, text="", text_color=style.WARNING, anchor="e", wraplength=300,
                                    justify="right")
        self.problem.pack(side="right", padx=10, fill="x", expand=True)
        head = ctk.CTkFrame(self.win, fg_color="transparent")
        head.pack(fill="x", padx=26, pady=(18, 6))
        self.dots = []
        for _ in range(STEPS):
            d = ctk.CTkFrame(head, width=26, height=5, corner_radius=3, fg_color=style.MENU_BUTTON)
            d.pack(side="left", padx=(0, 7))
            self.dots.append(d)
        self.step_label = ctk.CTkLabel(head, text="", text_color=style.MUTED, font=self._font(style.HINT_SIZE))
        self.step_label.pack(side="left", padx=6)
        self.body = ctk.CTkFrame(self.win, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=26)
        self.pages = {}
        for n, build in ((1, self._step_you), (2, self._step_ai), (3, self._step_mic), (4, self._step_done)):
            self.pages[n] = ctk.CTkFrame(self.body, fg_color="transparent")
            build(self.pages[n])

    def _step_you(self, p):
        ctk, c = self.ctk, self.cfg
        self._text(p, "Hi, I'm Jarvis.", size=style.TITLE_SIZE, bold=True)
        self._text(p, "Let's get me ready. It takes about 2 minutes.", muted=True)
        box = self._box(p)
        self.title_var = ctk.StringVar(value=c.get("user_title", "sir"))
        ctk.CTkEntry(self._row(box, "What should I call you?"), textvariable=self.title_var,
                     width=230).pack(side="right")
        self.pers_var = ctk.StringVar(value=PERSONALITY_LABELS.get(c.get("personality"), "Butler"))
        ctk.CTkOptionMenu(self._row(box, "My personality"), variable=self.pers_var,
                          values=list(PERSONALITY_LABELS.values()), width=230).pack(side="right")
        self.reply_var = ctk.StringVar(value=REPLY_LABELS.get(c.get("reply_mode"), "Both"))
        ctk.CTkOptionMenu(self._row(box, "How I reply"), variable=self.reply_var,
                          values=list(REPLY_LABELS.values()), width=230).pack(side="right")

    def _step_ai(self, p):
        ctk = self.ctk
        self.ai_title = self._text(p, "Give me a brain", size=style.TITLE_SIZE, bold=True)
        self.ai_intro = self._text(p, "", muted=True)
        box = self._box(p)
        # Which AI (shown only after "Use a different AI instead")
        self.ai_pick_row = self._row(box, "AI service")
        self.ai_var = ctk.StringVar(value=ai_label(OTHER_AIS[0]))
        ctk.CTkOptionMenu(self.ai_pick_row, variable=self.ai_var, values=[ai_label(k) for k in OTHER_AIS],
                          width=250, command=lambda _v: self._pick_ai(self._ai_key(self.ai_var.get()))
                          ).pack(side="right")
        row = self.get_key_row = self._row(box)
        self.get_key_btn = ctk.CTkButton(row, text="Get a free key ↗", width=150, command=self._open_key_page,
                                         **style.SECONDARY)
        self.get_key_btn.pack(side="left")
        tip(self.get_key_btn, TIPS["get_key"])
        self.get_key_hint = ctk.CTkLabel(row, text="", text_color=style.MUTED, font=self._font(style.HINT_SIZE))
        self.get_key_hint.pack(side="left", padx=10)
        self.key_row = self._row(box)
        self.key_entry = ctk.CTkEntry(self.key_row, show="*", placeholder_text="Paste your key here")
        self.key_entry.pack(side="left", fill="x", expand=True)
        self.test_btn = ctk.CTkButton(self.key_row, text="Test", width=80, command=self._test)
        self.test_btn.pack(side="right", padx=(8, 0))
        tip(self.test_btn, TIPS["Test"])
        tip(self.key_entry, TIPS["key"])
        self.model_row = self._row(box, "Model")
        self.model_var = ctk.StringVar(value="")
        self.model_menu = ctk.CTkComboBox(self.model_row, variable=self.model_var, values=[""], width=250)
        self.model_menu.pack(side="right")
        self.test_status = ctk.CTkLabel(box, text="", anchor="w", justify="left", wraplength=510)
        self.test_status.pack(fill="x")
        self.ai_rows = (self.ai_pick_row, self.get_key_row, self.key_row, self.model_row, self.test_status)
        self.ai_note = self._text(p, "", size=style.HINT_SIZE, muted=True)
        self.switch_btn = ctk.CTkButton(p, text="", height=26, fg_color="transparent", hover_color=style.HOVER_BG,
                                        text_color=style.ACCENT_TEXT, anchor="w", command=self._toggle_ai)
        self.switch_btn.pack(anchor="w")
        tip(self.switch_btn, TIPS["switch"])
        self._pick_ai(GEMINI)

    @staticmethod
    def _ai_key(label: str) -> str:
        return next((k for k in OTHER_AIS if ai_label(k) == label), OTHER_AIS[0])

    def _toggle_ai(self):
        self._pick_ai(self._ai_key(self.ai_var.get()) if self.ch["ai"] == GEMINI else GEMINI)

    def _pick_ai(self, ai):
        """Show step 2 for Gemini or for another AI."""
        if ai != self.ch["ai"]:
            self.key_entry.delete(0, "end")
            self.model_var.set("")
            self.model_menu.configure(values=[""])
            self.test_status.configure(text="")
        self.ch["ai"] = ai
        gem = ai == GEMINI
        self.ai_intro.configure(text="I use Google Gemini to think. The key is free and stays locked on this PC."
                                if gem else f"I'll think with {ai_label(ai)}." + (" Your key stays locked on this PC." if needs_key(ai)
                                                                   else " It needs no key."))
        url = GEMINI_KEY_URL if gem else providers.PRESETS[ai].get("key_url", "")
        self.get_key_btn.configure(text="Get a free key \u2197" if gem else "Get a key \u2197")
        self.get_key_hint.configure(text="Opens Google's key page in your browser." if gem
                                    else "Opens their key page in your browser.")
        self.key_entry.pack_forget()
        if needs_key(ai):
            self.key_entry.pack(side="left", fill="x", expand=True, before=self.test_btn)
        for row in self.ai_rows:
            row.pack_forget()
        show = [(self.ai_pick_row, not gem), (self.get_key_row, bool(url)), (self.key_row, True),
                (self.model_row, not gem), (self.test_status, True)]
        for row, on in show:
            if on:
                row.pack(fill="x", pady=3)
        note = "" if gem else " ".join(filter(None, (AI_NOTES.get(ai), OTHER_NOTE)))
        self.ai_note.configure(text=note)
        self.ai_note.pack_forget()
        if note:
            self.ai_note.pack(fill="x", pady=(0, 6), before=self.switch_btn)
        self.switch_btn.configure(text="Use a different AI instead ›" if gem else "‹ Use Google Gemini")

    def _open_key_page(self):
        import webbrowser
        ai = self.ch["ai"]
        url = GEMINI_KEY_URL if ai == GEMINI else providers.PRESETS[ai].get("key_url", "")
        if url:
            webbrowser.open(url)

    def _test(self):
        ai, key = self.ch["ai"], secrets.clean_key(self.key_entry.get())
        if needs_key(ai) and not key:
            return self.test_status.configure(text="Paste a key first.", text_color=style.WARNING)
        self.test_status.configure(text="Testing...", text_color=style.MUTED)

        def work():
            models, ok = [], False
            if ai == GEMINI:
                ok, msg = self.h.call("test_key", key, default=(False, "Could not test the key."))
                msg = ("✓ Key works. " if ok else "Key problem: ") + str(msg)
            else:
                entry = providers.new_entry(ai)
                try:
                    models = providers.make_adapter(entry).list_models(key)
                    ok = bool(models)
                    msg = (f"✓ It works. Pick a model ({len(models)} available)." if models
                           else "It answered, but listed no models. Type a model name.")
                except providers.ProviderError as ex:
                    msg = "Key problem: " + ("the key was refused." if ex.code in (401, 403) else str(ex)[:160])
                except Exception as ex:
                    log.info("guide test %s failed: %s", ai, ex)
                    msg = (f"Couldn't reach {ai_label(ai)}." +
                           (" Is Ollama running?" if ai == "ollama" else " Check the internet."))
            self._later(lambda: self._tested(ok, msg, models))
        threading.Thread(target=work, name="guide-test", daemon=True).start()

    def _tested(self, ok, msg, models):
        self.test_status.configure(text=msg, text_color=("#13865e", "#3cebaa") if ok else style.WARNING)
        if models:
            self._models = models
            self.model_menu.configure(values=models)
            if self.model_var.get() not in models:
                self.model_var.set(models[0])

    def _step_mic(self, p):
        ctk = self.ctk
        self._text(p, "Which mic should I listen to?", size=style.TITLE_SIZE, bold=True)
        self._text(p, "I only ever listen to this one, so game sound and Discord can't wake me.", muted=True)
        box = self._box(p)
        try:
            from ..voice import devices
            ins = [d["name"] for d in devices.list_inputs(self.cfg.get("allowed_virtual_mics", ()))]
        except Exception:
            log.exception("could not list microphones")
            ins = []
        self.mic_var = ctk.StringVar(value=self.cfg.get("mic_device") or DEFAULT_DEVICE)
        ctk.CTkOptionMenu(self._row(box, "Microphone"), variable=self.mic_var, values=[DEFAULT_DEVICE, *ins],
                          width=300, command=lambda v: self.h.call("use_mic", "" if v == DEFAULT_DEVICE else v)
                          ).pack(side="right")
        row = self._row(box, "Speak to test")
        self.meter = ctk.CTkProgressBar(row, width=320)
        self.meter.set(0)
        self.meter.pack(side="right")
        row = self._row(box)
        wake_btn = ctk.CTkButton(row, text="Try \"Hey Jarvis\"", width=130, command=self._test_wake,
                                 **style.SECONDARY, state="normal" if self.h.get("test_wake") else "disabled")
        wake_btn.pack(side="left")
        tip(wake_btn, TIPS["wake"])
        self.wake_label = ctk.CTkLabel(row, text="", anchor="w")
        self.wake_label.pack(side="left", padx=10)
        self._text(p, "No graphics card needed. If the bar doesn't move when you talk, pick another mic.",
                   size=style.HINT_SIZE, muted=True)

    def _test_wake(self):
        self.wake_label.configure(text="Say \"Hey Jarvis\" now (10 seconds)...", text_color=style.TEXT)
        self.h.call("test_wake", self.wake_result)

    def wake_result(self, text):
        """Called from any thread with the outcome of the wake word test."""
        self._later(lambda: self.wake_label.configure(text=text))

    def _poll_meter(self):
        if self.step != 3:
            self._meter_job = None
            return
        try:
            self.meter.set(max(0.0, min(1.0, float(self.h.call("mic_level", default=0.0) or 0.0))))
            self._meter_job = self.win.after(100, self._poll_meter)
        except Exception:
            self._meter_job = None

    def _step_done(self, p):
        ctk, c = self.ctk, self.cfg
        self._text(p, "Last bit, then try me", size=style.TITLE_SIZE, bold=True)
        box = self._box(p)
        self.city_var = ctk.StringVar(value=c.get("home_city", ""))
        ctk.CTkEntry(self._row(box, "Home city (for the weather)"), textvariable=self.city_var, width=230,
                     placeholder_text="for example Leeds").pack(side="right")
        self.autostart_var = ctk.BooleanVar(value=bool(c.get("start_with_windows")))
        ctk.CTkSwitch(self._row(box, "Start Jarvis when Windows starts"), text="", width=46,
                      variable=self.autostart_var, onvalue=True, offvalue=False).pack(side="right")
        self.extras_var = ctk.BooleanVar(value=True)
        ctk.CTkSwitch(self._row(box, "Show me the extra features next"), text="", width=46,
                      variable=self.extras_var, onvalue=True, offvalue=False).pack(side="right")
        self._text(p, "When you click Finish, say:", pady=(6, 4))
        say = ctk.CTkFrame(p, fg_color=style.INNER_BG, border_width=1, border_color=style.ACCENT)
        say.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(say, text="\"Hey Jarvis, what time is it?\"", anchor="w",
                     font=self._font(16)).pack(fill="x", padx=14, pady=10)
        self._text(p, "Everything here can be changed later: right-click the tray icon > Open settings.",
                   size=style.HINT_SIZE, muted=True)

    # ---- moving between steps
    def collect(self) -> dict:
        ch = dict(self.ch)
        ch.update(user_title=self.title_var.get(), home_city=self.city_var.get(),
                  personality=next((k for k, v in PERSONALITY_LABELS.items() if v == self.pers_var.get()), "butler"),
                  reply_mode=next((k for k, v in REPLY_LABELS.items() if v == self.reply_var.get()), "both"),
                  key=self.key_entry.get(), model=self.model_var.get(), mic_device=self.mic_var.get(),
                  start_with_windows=bool(self.autostart_var.get()))
        return ch

    def show_step(self, n):
        for page in self.pages.values():
            page.pack_forget()
        self.step = n
        self.pages[n].pack(fill="both", expand=True)
        for i, d in enumerate(self.dots, 1):
            d.configure(fg_color=style.ACCENT if i <= n else style.MENU_BUTTON)
        self.step_label.configure(text=f"Step {n} of {STEPS}")
        self.problem.configure(text="")
        self.back_btn.pack_forget()
        self.later_btn.pack_forget()
        (self.later_btn if n == 1 else self.back_btn).pack(side="left")
        self.next_btn.configure(text="Finish" if n == STEPS else "Next")
        if n == 3 and self._meter_job is None:
            self._poll_meter()

    def next(self):
        problem = step_problem(self.step, self.collect())
        if problem:
            return self.problem.configure(text=problem)
        if self.step < STEPS:
            return self.show_step(self.step + 1)
        self.finish()

    def back(self):
        if self.step > 1:
            self.show_step(self.step - 1)

    def finish(self):
        ch = self.collect()
        cfg, pid = apply_choices(self.cfg, ch)
        key = secrets.clean_key(ch.get("key", ""))
        if key:
            if pid == GEMINI:
                secrets.set_api_key(key)
            else:
                secrets.set_provider_key(pid, key)
        config.save(cfg)
        self.cfg, self.done = cfg, True
        self.h.call("apply", cfg)
        self.close()
        if self.extras_var.get():
            self.h.call("open_extras")

    def later(self):
        self.close()
        if not self.done:
            self.h.call("open_settings")

    def close(self):
        self.step = 0
        try:
            self.win.destroy()
        except Exception:
            pass

    def show(self):
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def _later(self, fn):
        try:
            self.win.after(0, fn)
        except Exception:
            pass
