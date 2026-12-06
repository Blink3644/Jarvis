"""The windowed front end (Stage A4): tray icon + on-screen panel + settings window.

Threads: the panel owns the only Tk thread; the settings window is created on it via
overlay.call(). The tray runs on its own pystray thread. Voice runs on its own threads.
"""
import datetime
import importlib
import logging
import threading

from .. import autostart, config, greeting, instance

log = logging.getLogger(__name__)


class FrontEnd:
    """What the voice loop and the brain talk to: forwards to the panel and the tray icon."""

    def __init__(self, overlay, tray):
        self.overlay, self.tray = overlay, tray

    def status(self, state):
        self.overlay.status(state)
        self.tray.set_state(state)

    def user_text(self, text):
        self.overlay.user_text(text)

    def reply_text(self, chunk, final=False):
        self.overlay.reply_text(chunk, final)

    def jumpscare(self, image, size, see_through):
        self.overlay.jumpscare(image, size, see_through)

    def notice(self, msg):
        self.overlay.notice(msg)
        if "microphone" in msg.lower() and ("can't find" in msg.lower() or "isn't connected" in msg.lower()):
            self.tray.warn(msg)


def brief_sources(cfg):
    """(weather_fn, extras) for the Daily brief: used at startup and by the morning brief."""
    def weather_fn(city):
        from jarvis.pc.weather import make_get_weather
        return weather_line(make_get_weather(cfg), city)
    extras = []
    for mod in ("google_calendar", "clickup"):      # optional; '' when not set up
        try:
            m = importlib.import_module(f"jarvis.pc.{mod}")
            extras.append(lambda m=m: m.brief_line(cfg))
        except Exception:
            log.exception("brief source %s unavailable", mod)
    return weather_fn, extras


def weather_line(get_weather, city):
    """One short sentence for the daily brief, from weather.get_weather's dict."""
    w = get_weather(city)
    if not w or "error" in w:
        return ""
    now = w.get("now", {})
    day = (w.get("forecast") or [{}])[0]
    t = now.get("temperature_c")
    bits = [f"In {w.get('place', city).split(',')[0]} it's {round(t)} degrees and {now.get('conditions', '').lower()}"
            if t is not None else ""]
    if day.get("high_c") is not None:
        bits.append(f"with a high of {round(day['high_c'])}")
    if day.get("rain_chance_percent"):
        bits.append(f"and a {day['rain_chance_percent']} percent chance of rain")
    return (" ".join(b for b in bits if b) + ".") if bits[0] else ""


def test_key(cfg, key):
    """(ok, message) without using generation quota: just look up the backup model."""
    from google import genai
    from google.genai import types
    from ..brain import classify
    try:
        client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=15_000))
        client.models.get(model=cfg["model_fallback"])   # keep `client` alive or the SDK closes it
        return True, "Google accepted it."
    except Exception as e:
        kind = classify(e)
        log.info("key test failed: %s", kind)
        return False, {"bad_key": "Google rejected this key.",
                       "offline": "I can't reach the internet.",
                       "model_missing": "The key works, but the backup model name is wrong."}.get(
                           kind, "Something went wrong; details are in the log.")


PANEL_KEYS = ("overlay_pos", "overlay_widths")     # set only by dragging the pop-up in move mode


def _link():
    from jarvis.core.link import link
    return link


def linked_pc_lines() -> list[str]:
    """For the tray menu: 'Laptop: on' per paired PC (empty when the link is off)."""
    lk = _link()
    if not lk.running:
        return []
    return [f"{s['name']}: {s['state']}" for s in lk.peer_states()]


class App:
    def __init__(self, cfg, brain, registry, start_voice):
        from .overlay import Overlay
        from .tray import Tray
        self.cfg, self.brain, self.registry = cfg, brain, registry
        self.va = None
        self.settings = None
        self.guide = None
        self.extras = None
        self.done = threading.Event()
        self.overlay = Overlay(cfg, on_moved=self._moved, on_move_done=self._move_done)
        self.tray = Tray(self.open_settings, self._mute, self.quit, linked_pcs=linked_pc_lines,
                         on_move_panel=self.move_panel, is_moving=lambda: self.panel_moving,
                         on_feedback=self.open_feedback)
        self.ui = FrontEnd(self.overlay, self.tray)
        self._start_voice = start_voice
        self.update_info = None
        self.link_popup = None
        _link().on_link_request = self._link_requested
        self.panel_moving = False      # tray tick for "Move on-screen panel" (the panel applies it on its own thread)
        from jarvis.core.voice.wake_train.kit import Trainer
        self.wake_trainer = Trainer(on_done=self._wake_trained)   # "Make my own wake word"

    # ---------- lifecycle ----------
    def run(self):
        if not self.overlay.start():
            log.error("on-screen panel could not start (no Tk?)")
        self.tray.start()
        instance.listen_for_second_launch(self.open_settings)
        self._sync_autostart()
        try:
            self.va = self._start_voice(self.cfg, self.brain, self.ui)
        except Exception:
            log.exception("voice failed to start")
            self.ui.notice("Voice couldn't start. Details are in the log.")
            self.tray.warn("Voice couldn't start. Details are in the log.")
        if self.va:
            self._chain_speaking()
        self._greet()
        self.wake_trainer.resume()       # a wake word that was still being made when Jarvis closed
        threading.Thread(target=self._startup_update_check, name="update-check", daemon=True).start()
        from jarvis.core.secrets import get_api_key, get_provider_key, looks_like_key
        others = [p for p in self.cfg.get("providers") or [] if p.get("kind") != "gemini"
                  and p.get("enabled", True) and (p.get("preset") == "ollama" or get_provider_key(p["id"]))]
        if not looks_like_key(get_api_key() or "") and not others:
            self.ui.notice("Welcome! Let's set me up.")
            self.open_setup_guide()
        self.done.wait()
        self._shutdown()

    STEP_TIMEOUT = 1.5          # seconds each shutdown step may take before we move on
    WATCHDOG_S = 6.0            # after Quit, the process ends by this time no matter what

    def quit(self):
        log.info("Quit requested")
        if not self.done.is_set():
            # If the main thread is stuck somewhere (e.g. still starting voice), still exit.
            t = threading.Timer(self.WATCHDOG_S, self._force_exit, args=("watchdog",))
            t.daemon = True
            t.start()
        self.done.set()

    def _step(self, name, fn, timeout=None):
        """Run fn in a helper thread; if it hangs, log it and carry on."""
        err = []

        def run():
            try:
                fn()
            except Exception as e:
                err.append(e)
                log.exception("shutdown step '%s' failed", name)
        t = threading.Thread(target=run, name=f"shutdown-{name}", daemon=True)
        t.start()
        t.join(self.STEP_TIMEOUT if timeout is None else timeout)
        if t.is_alive():
            log.warning("shutdown step '%s' stuck; skipping it", name)
            return False
        return not err

    def _shutdown(self):
        log.info("shutting down")
        if getattr(self, "wake_trainer", None):
            self._step("wake training", self.wake_trainer.close)
        if self.va:
            self._step("voice", self.va.stop, timeout=2.5)
        self._step("brain", self.brain.close)
        self._step("link", _link().stop, timeout=2.5)
        self._step("tray", self.tray.stop)

        def overlay():
            self.overlay.stop()
            if self.overlay.thread:
                self.overlay.thread.join(self.STEP_TIMEOUT)
                if self.overlay.thread.is_alive():
                    raise TimeoutError("panel thread did not end")
        self._step("panel", overlay, timeout=self.STEP_TIMEOUT + 0.5)
        self._force_exit("normal")

    def _force_exit(self, why):
        """End the process now. Audio drivers, Tk on a side thread and native libraries can
        hang Python's normal exit (atexit/thread joins), so skip it once our own cleanup ran."""
        log.info("exiting (%s)", why)
        alive = [t.name for t in threading.enumerate()
                 if t is not threading.current_thread() and t.is_alive() and not t.daemon]
        if alive:
            log.info("threads still running at exit: %s", ", ".join(alive))
        logging.shutdown()
        self._exit(0)

    @staticmethod
    def _exit(code):
        import os
        os._exit(code)

    # ---------- wiring ----------
    def _chain_speaking(self):
        sp = self.va.speaker
        inner = sp.on_speaking

        def on_speaking(on):
            if inner:
                inner(on)
            self.overlay.set_speaking(on)
            if on:
                self.tray.set_state("speaking")
        sp.on_speaking = on_speaking

    def _greet(self):
        try:
            weather_fn, extras = brief_sources(self.cfg)
            text = greeting.startup_text(self.cfg, datetime.datetime.now(), weather_fn, extras)
        except Exception:
            log.exception("greeting failed")
            return
        if not text:
            return
        if self.cfg.get("reply_mode", "both") != "spoken" or not self.va:
            self.ui.notice(text)
        if self.va and self.cfg.get("reply_mode", "both") != "text":
            self.va.speaker.say(text)

    def _startup_update_check(self):
        """At most once a day: look for a newer release and mention it. Never installs anything."""
        from jarvis.core import updater
        try:
            if not updater.due_today() or updater.why_cant_update():
                return
            info = updater.check()
        except Exception as e:
            log.info("startup update check skipped: %s", e)
            return
        if info:
            self.update_info = info
            msg = f"Jarvis version {info.version} is available. Open settings, About page, to update."
            self.ui.notice(msg)
            self.tray.warn(msg)

    def install_update(self, folder):
        from jarvis.core import updater
        try:
            updater.launch_installer(folder)
        except Exception:
            log.exception("could not start the updater")
            self.ui.notice("I couldn't start the update. Details are in the log.")
            return
        self.quit()

    def _sync_autostart(self):
        try:
            want = bool(self.cfg.get("start_with_windows"))
            if want and autostart.current() != autostart.default_command():
                autostart.enable()          # also repairs an old or moved command
            elif not want and autostart.is_enabled():
                autostart.disable()
        except Exception:
            log.exception("start-with-Windows setting failed")

    def _moved(self, x, y):
        self.cfg["overlay_pos"] = [x, y]
        config.save(self.cfg)

    def move_panel(self, on=True):
        """Tray "Move on-screen panel": the panel stops being click-through so it can be dragged."""
        self.panel_moving = bool(on)
        self.overlay.set_move_mode(self.panel_moving)
        self.tray.refresh_menu()

    def _move_done(self):
        self.panel_moving = False
        self.tray.refresh_menu()       # the panel ended move mode itself (double/right-click)

    def _mute(self, muted=None):
        if self.va:
            self.va.muted = bool(muted)
        self.tray.set_muted(bool(muted))
        self.ui.notice("Microphone muted." if muted else "Microphone on. I'm listening again.")

    # ---------- settings window ----------
    def open_settings(self):
        self.overlay.call(self._open_settings_on_tk)

    def _link_requested(self, name):
        """Another Jarvis PC clicked Link next to this one (link thread): show the type-the-code popup."""
        self.ui.notice(f"{name} wants to link with this PC.")
        self.overlay.call(lambda: self._show_link_popup(name))

    def _show_link_popup(self, name):
        import customtkinter as ctk
        from . import link_request
        try:
            self.link_popup = link_request.show(ctk, self.overlay.root, name, current=self.link_popup,
                                                open_settings=self._hooks().open_settings)
        except Exception:
            log.exception("could not show the link request")

    def open_setup_guide(self):
        self.overlay.call(self._open_setup_guide_on_tk)

    def _open_setup_guide_on_tk(self):
        from .setup_guide import SetupGuide
        try:
            self.guide = SetupGuide(self.overlay.root, self.cfg, self._hooks())
            self.guide.show()
        except Exception:
            log.exception("could not open the setup guide")
            self._open_settings_on_tk()

    def open_extras(self):
        self.overlay.call(self._open_extras_on_tk)

    def _open_extras_on_tk(self):
        """The extra features guide. An open Settings window closes first, so it can't save over the guide."""
        from .extras_guide import ExtrasGuide
        if self.settings is not None:
            self.settings.close()
            self.settings = None
        try:
            self.extras = ExtrasGuide(self.overlay.root, self.cfg, self._hooks())
            self.extras.present()
        except Exception:
            log.exception("could not open the extra features guide")
            self.ui.notice("The extra features guide couldn't open. Details are in the log.")

    def open_feedback(self):
        self.overlay.call(self._open_feedback_on_tk)

    def _open_feedback_on_tk(self):
        import customtkinter as ctk
        from .feedback_window import open_window
        try:
            open_window(ctk, self.overlay.root)
        except Exception:
            log.exception("could not open the feedback window")
            self.ui.notice("Feedback window couldn't open. Details are in the log.")

    def _open_settings_on_tk(self):
        from .settings_window import SettingsWindow
        if self.settings is not None:
            try:
                if self.settings.win.winfo_exists():
                    self.settings.show()
                    return
            except Exception:
                pass
        self.settings = SettingsWindow(self.overlay.root, self.cfg, self._hooks())
        self.settings.show()

    def _swap_wake(self, quiet=False):
        """Load the newly chosen wake word (a few seconds) and hand it to the voice loop."""
        from jarvis.core.voice import wakewords
        try:
            wake, fell_back = wakewords.load(self.cfg.get("wake_model"))
        except Exception:
            log.exception("could not load the wake word")
            return
        self.va.wake = wake
        self.va.wake_reset_pending = True
        name = wakewords.nice_name(wakewords.DEFAULT if fell_back else self.cfg.get("wake_model") or "")
        if fell_back:
            self.va.ui.notice("That wake word couldn't be loaded, so I'm using \"Hey Jarvis\".")
        elif not quiet:
            self.va.ui.notice(f'Wake word is now "{name}".')

    def _wake_trained(self, status):
        """A wake word finished training (background thread): switch to it, or say what went wrong."""
        from jarvis.core.voice import wakewords
        if status.stage != "finished":
            self.ui.notice(f'Making "{status.phrase.title()}" didn\'t work: {status.error}. Details are in the log.')
            return
        self.cfg["wake_model"] = status.model
        try:
            from jarvis.core import config as cfgmod
            saved = cfgmod.load()
            saved["wake_model"] = status.model
            cfgmod.save(saved)
        except Exception:
            log.exception("could not save the new wake word")
        name = wakewords.nice_name(status.model)
        if self.va:
            self._swap_wake(quiet=True)
        self.ui.notice(f'"{name}" is ready and switched on. Switch back any time in Settings > Voice.')

    def _hooks(self):
        app = self

        class Hooks:
            def test_key(self, key):
                return test_key(app.cfg, key)

            def test_wake(self, report_to=None):
                show = report_to or app.settings.wake_result     # the setup guide passes its own
                if not app.va:
                    return show("Voice isn't running.")
                app.va.test_wake(10)

                def report():
                    best = app.va.wake_test_best
                    need = app.va.wake_threshold()
                    show(
                        f"Best score {best:.2f} (needs {need:.2f}). " +
                        ("Good." if best >= need else "Too low: raise the sensitivity or move closer."))
                threading.Timer(10.5, report).start()

            def self_check_env(self):
                from jarvis.core import selfcheck
                lk = _link()
                return selfcheck.Env(app.cfg, va=app.va, link=lk if lk.running else None)

            def mic_level(self):
                return getattr(app, "_level", 0.0)

            def voice_volume(self):
                from jarvis.core.voice import volume
                return volume.clamp(app.cfg.get("voice_volume"))

            def set_voice_volume(self, percent, done):
                """Settings slider: the speaker reads app.cfg per 50 ms block, so it's heard at once.
                On release: save it and play the listening beep at the new volume as a sample."""
                from jarvis.core.voice import volume
                app.cfg["voice_volume"] = volume.clamp(percent)
                if done:
                    config.save(app.cfg)
                    if app.va:
                        from jarvis.core.voice.speaker import SOUNDS
                        app.va.speaker.play_now(SOUNDS["listen"])

            def use_mic(self, name):                 # setup guide: listen on this mic now (saved at Finish)
                app.cfg["mic_device"] = name
                if app.va:
                    app.va.events.put("reopen_mic")

            def open_settings(self, page=None):
                app._open_settings_on_tk()
                if page and app.settings is not None and page in app.settings.pages:
                    app.settings.show_page(page)

            def open_extras(self):
                app._open_extras_on_tk()

            def gpu_names(self):
                from .extras_guide import windows_gpu_names
                return windows_gpu_names()

            def reopen_mic(self):
                if app.va:
                    app.va.events.put("reopen_mic")

            def preview_look(self, key, side=None):
                app.overlay.preview_look(key, side)

            def set_panel_size(self, percent, done):
                """Settings > Look > Size slider: the pop-up shows at that size while dragging; saved on release."""
                from jarvis.core.ui.overlay import clamp_size
                app.overlay.set_size(clamp_size(percent))
                if done:
                    app.overlay.call(lambda: config.save(app.cfg))    # after the pop-up has moved its corner

            def apply(self, cfg):
                old_wake = app.cfg.get("wake_model")
                # These windows save a copy of the config taken when they opened. The pop-up's spot
                # and widths are only set by dragging it, so keep the live ones, not that old copy.
                panel = {k: app.cfg[k] for k in PANEL_KEYS if k in app.cfg}
                stale = any(cfg.get(k) != v for k, v in panel.items())
                app.cfg.clear()
                app.cfg.update(cfg)          # brain, voice and tools share this dict
                app.cfg.update(panel)
                if stale:
                    config.save(app.cfg)     # the window already wrote its old copy to disk
                app.overlay.set_theme(cfg.get("theme", "hud"))
                app._sync_autostart()
                threading.Thread(target=_link().apply, args=(cfg,), name="link-apply", daemon=True).start()
                if app.va and cfg.get("wake_model") != old_wake:
                    threading.Thread(target=app._swap_wake, daemon=True).start()

            def clear_history(self):
                from jarvis.core.history import HistoryStore
                HistoryStore(app.cfg).clear_all()

            def check_usage(self):
                return app.brain.usage.summary()

            def update_info(self):
                return app.update_info

            def install_update(self, folder):
                app.install_update(folder)

            # "What Jarvis knows" tab (core never imports pc at module level)
            def profile_facts(self):
                from jarvis.pc import profile
                return profile.load_facts()

            def profile_update(self, fact_id, text, *game):    # game: name, or "" for all games
                from jarvis.pc import profile
                return profile.update_fact(fact_id, text, *game)

            def profile_delete(self, fact_id):
                from jarvis.pc import profile
                return profile.delete_fact(fact_id)

            def profile_forget_all(self):
                from jarvis.pc import profile
                return profile.forget_all()

            def tool_names(self):
                return [d["name"] for d in app.registry.declarations()]

            # "Make my own wake word"
            def wake_train_start(self, phrase, my_voice):
                app.wake_trainer.start(phrase, my_voice)

            def wake_train_status(self):
                return app.wake_trainer.status

            def wake_train_stop(self):
                app.wake_trainer.stop()

            def record_takes(self, fn):
                """Send mic frames to fn and hold the wake word (fn=None stops). False if voice is off."""
                if not app.va:
                    return False
                app.va.hold_wake = fn is not None
                app.va.take_tap = fn
                return True

        if self.va:
            from jarvis.core.voice.mic import level
            self._level = 0.0

            def tap(frame):
                self._level = level(frame)
            self.va.tap = tap
        return Hooks()
