"""Settings > Voice > "Make my own wake word...": the three-step window (approved mockup, 2026-12-06).

1. Type the phrase (and keep "Record my voice too" ticked), click Start.
2. Only if ticked: say the phrase 20 times; it moves on by itself after each take.
3. Progress. The window can be closed; Jarvis keeps going and says when the new wake word is switched on.
"""
import logging
import queue
import shutil
import time

from . import style

log = logging.getLogger(__name__)
TAKES = 20
RECORD_TIMEOUT_S = 240          # give up waiting for takes after 4 minutes and train with what we have


class WakeMaker:
    def __init__(self, ctk, parent, hooks, on_finished=None):
        from jarvis.core.voice.wake_train import kit
        self.ctk, self.h, self.kit = ctk, hooks, kit
        self.on_finished = on_finished or (lambda name: None)
        self.top = ctk.CTkToplevel(parent)
        self.top.title("Make my own wake word")
        self.top.geometry("500x470")
        self.top.transient(parent)
        self.top.protocol("WM_DELETE_WINDOW", self.close)
        self.body = None
        self.frames: queue.Queue = queue.Queue(maxsize=400)
        self.recording = False
        st = self.h.call("wake_train_status")
        if st is not None and st.running:
            self.progress_page()
        else:
            self.start_page()

    # ---- helpers
    def page(self, title, sub):
        if self.body is not None:
            self.body.destroy()
        ctk = self.ctk
        self.body = ctk.CTkFrame(self.top, fg_color=style.CARD_BG, corner_radius=style.RADIUS + 2)
        self.body.pack(fill="both", expand=True, padx=12, pady=12)
        ctk.CTkLabel(self.body, text=title, anchor="w", font=style.font(ctk, 18, bold=True)).pack(
            fill="x", padx=16, pady=(16, 2))
        self.text(sub, muted=True)
        return self.body

    def text(self, s, muted=False, parent=None, **kw):
        lab = self.ctk.CTkLabel(parent or self.body, text=s, anchor="w", justify="left", wraplength=440,
                                text_color=style.MUTED if muted else style.TEXT,
                                font=style.font(self.ctk, style.HINT_SIZE if muted else None), **kw)
        lab.pack(fill="x", padx=16, pady=(4, 0))
        return lab

    def buttons(self, *specs):
        row = self.ctk.CTkFrame(self.body, fg_color="transparent")
        row.pack(side="bottom", fill="x", padx=16, pady=16)
        self.button = {}
        for text, cmd, main in reversed(specs):
            kw = {} if main else style.SECONDARY
            self.button[text] = self.ctk.CTkButton(row, text=text, command=cmd, width=110, **kw)
            self.button[text].pack(side="right", padx=(8, 0))
        return row

    def close(self):
        self.stop_recording()
        try:
            self.top.destroy()
        except Exception:
            pass

    # ---- 1. phrase
    def start_page(self):
        ctk = self.ctk
        b = self.page("Make my own wake word",
                      "Type what you want to say instead of \"Hey Jarvis\". Jarvis does the rest by itself.")
        self.text("Wake phrase").configure(font=style.font(ctk, bold=True))
        self.phrase = ctk.CTkEntry(b, placeholder_text="hey computer", width=440)
        self.phrase.pack(anchor="w", padx=16, pady=(4, 0))
        self.hint = self.text("Two or three words works best. One short word wakes by mistake.", muted=True)
        self.my_voice = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(b, text="Record my voice too (recommended)", variable=self.my_voice).pack(
            anchor="w", padx=16, pady=(14, 0))
        self.text("About 2 minutes: say it 20 times. Makes it much more reliable for you.", muted=True)
        info = ctk.CTkFrame(b, fg_color=style.INNER_BG, corner_radius=style.RADIUS)
        info.pack(fill="x", padx=16, pady=(14, 0))
        for line in self.kit.estimate_lines():
            ctk.CTkLabel(info, text=line, anchor="w", justify="left", wraplength=420).pack(
                fill="x", padx=12, pady=(6, 0))
        ctk.CTkLabel(info, text="").pack(pady=0)
        self.buttons(("Cancel", self.close, False), ("Start", self.start, True))
        self.phrase.focus_set()
        self.phrase.bind("<Return>", lambda e: self.start())

    def start(self):
        phrase = self.phrase.get().strip()
        problem = self.kit.check_phrase(phrase)
        if problem:
            self.hint.configure(text=problem, text_color=style.WARNING)
            return
        self.chosen = phrase
        if self.my_voice.get() and self.h.call("record_takes", self.frames.put_nowait, default=False):
            self.record_page()
        else:
            self.begin(None)

    # ---- 2. say it 20 times
    def record_page(self):
        from jarvis.core.voice.wake_train import record
        ctk = self.ctk
        self.page("Say your wake phrase",
                  "Say it normally, like you would to wake Jarvis. It moves on by itself after each one.")
        ctk.CTkLabel(self.body, text=f"“{self.chosen}”", font=style.font(ctk, 26, bold=True)).pack(
            pady=(22, 6))
        row = ctk.CTkFrame(self.body, fg_color="transparent")
        row.pack(pady=10)
        self.dots = []
        for _ in range(TAKES):
            d = ctk.CTkFrame(row, width=12, height=12, corner_radius=6, fg_color=style.MENU_BUTTON)
            d.pack(side="left", padx=3)
            self.dots.append(d)
        self.count = ctk.CTkLabel(self.body, text=f"0 of {TAKES}", text_color=style.MUTED)
        self.count.pack()
        self.text("Mic level")
        self.meter = ctk.CTkProgressBar(self.body, height=6, progress_color=style.ACCENT)
        self.meter.set(0)
        self.meter.pack(fill="x", padx=16, pady=(6, 0))
        self.buttons(("Skip the rest", self.finish_recording, False))
        self.cutter = record.Takes()
        self.takes_dir = self.kit.home() / "my_voice"
        shutil.rmtree(self.takes_dir, ignore_errors=True)
        self.got = 0
        self.recording = True
        self.record_until = time.monotonic() + RECORD_TIMEOUT_S
        self.poll_takes()

    def poll_takes(self):
        if not self.recording:
            return
        from jarvis.core.voice.wake_train import record
        level = 0.0
        while True:
            try:
                f = self.frames.get_nowait()
            except queue.Empty:
                break
            level = max(level, record.rms(f))
            take = self.cutter.feed(f)
            if take is not None and self.got < TAKES:
                record.save(take, self.takes_dir / f"take_{self.got:02d}.wav")
                self.dots[self.got].configure(fg_color=style.ACCENT)
                self.got += 1
                self.count.configure(text=f"{self.got} of {TAKES}")
        self.meter.set(min(1.0, level / 8000))
        if self.got >= TAKES or time.monotonic() > self.record_until:
            return self.finish_recording()
        self.top.after(50, self.poll_takes)

    def stop_recording(self):
        if self.recording:
            self.recording = False
            self.h.call("record_takes", None)

    def finish_recording(self):
        self.stop_recording()
        self.begin(self.takes_dir if getattr(self, "got", 0) >= 5 else None)

    # ---- 3. progress
    def begin(self, my_voice):
        self.h.call("wake_train_start", self.chosen, my_voice)
        self.progress_page()

    def progress_page(self):
        ctk = self.ctk
        st = self.h.call("wake_train_status")
        self.page(f"Making “{(st.phrase if st else '').title()}”",
                  "You can close this window. Jarvis tells you when it's ready.")
        self.steps = ctk.CTkFrame(self.body, fg_color="transparent")
        self.steps.pack(fill="x", padx=16, pady=(12, 0))
        self.bar = ctk.CTkProgressBar(self.body, height=8, progress_color=style.ACCENT)
        self.bar.set(0)
        self.bar.pack(fill="x", padx=16, pady=(14, 0))
        self.left = self.text("", muted=True)
        self.buttons(("Stop", self.stop_training, False), ("Close", self.close, True))
        self.shown_stage = None
        self.poll_progress()

    def stop_training(self):
        self.h.call("wake_train_stop")
        self.close()

    def poll_progress(self):
        try:
            if not self.top.winfo_exists():
                return
        except Exception:
            return
        st = self.h.call("wake_train_status")
        if st is None:
            return
        if st.stage != self.shown_stage:
            self.shown_stage = st.stage
            for w in self.steps.winfo_children():
                w.destroy()
            marks = {"done": ("✓ ", "#5fd38d"), "now": ("● ", style.ACCENT_TEXT), "todo": ("○ ", style.MUTED)}
            for state, line in self.kit.stage_lines(st.stage):
                mark, color = marks[state]
                self.ctk.CTkLabel(self.steps, text=mark + line, anchor="w", text_color=color).pack(fill="x")
        self.bar.set(st.frac)
        if not st.running and "Stop" in self.button:
            self.button.pop("Stop").destroy()          # nothing left to stop
        if st.stage == "finished":
            self.left.configure(text=f"“{st.phrase.title()}” is ready and switched on. "
                                     "Switch back any time in Settings > Voice.")
            self.on_finished(st.model)
            return
        if st.stage == "failed":
            self.left.configure(text=f"It didn't work: {st.error}. Details are in the log.", text_color=style.WARNING)
            return
        if st.stage == "stopped":
            self.left.configure(text="Stopped.")
            return
        self.left.configure(text=self.kit.time_left(st.frac, time.monotonic() - st.started))
        self.top.after(1000, self.poll_progress)
