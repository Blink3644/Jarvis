"""Proactive briefings: Jarvis speaks first. Both parts are off by default.

- Calendar heads-up (cfg["calendar_headsup"]): says 'Heads up: "X" starts in 10 minutes.'
  Event titles are data only: they are spoken and shown, never sent to the AI or acted on.
- ClickUp heads-up (cfg["clickup_headsup"]): says 'Heads up: ClickUp task "X" is due in 30 minutes.'
  Only my open tasks that have a due time. Task names are data only, like event titles.
- Morning brief (cfg["morning_brief"] at cfg["morning_brief_time"]): the same text as the
  'Daily brief' startup greeting, once a day.
- get_morning_brief (AI tool): the same brief on request ("give me my morning brief"), at any time,
  whether or not the automatic morning brief is on. It doesn't change the automatic one's schedule.
  It brings Calendar/ClickUp text into the chat, so it is brings_data=True.
Timed reminders live in timers.py.
"""
import datetime as dt
import json
import logging
import threading
import time

from jarvis.core import greeting, paths
from jarvis.core.registry import Registry, Tool
from jarvis.pc import clickup as cu, google_calendar as gcal
from jarvis.pc.timers import parse_clock

log = logging.getLogger(__name__)

TICK_S = 30                 # how often the loop wakes
CALENDAR_REFRESH_S = 300    # how often Google Calendar / ClickUp is asked (when its heads-up is on)
BRIEF_WINDOW_MIN = 60       # if Jarvis starts up to an hour after the brief time, still give it


def _default_brief(cfg, now):
    try:
        from jarvis.core.ui.app import brief_sources
        weather_fn, extras = brief_sources(cfg)
    except Exception:
        log.exception("brief sources unavailable")
        weather_fn, extras = None, ()
    return greeting.daily_brief(cfg, now, weather_fn, extras)


class Briefings:
    def __init__(self, cfg, announce, now_fn=None, fetch_events=None, brief_fn=None, state_path=None,
                 fetch_tasks=None):
        self.cfg = cfg
        self.announce = announce
        self.now_fn = now_fn or (lambda: dt.datetime.now().astimezone())
        self.fetch_events = fetch_events or (lambda now: gcal.upcoming(now))
        self.fetch_tasks = fetch_tasks or (lambda now, minutes: cu.upcoming(self.cfg, now, minutes))
        self.brief_fn = brief_fn or _default_brief
        self.state_path = state_path or paths.data_dir() / "briefings.json"
        self.events: list[dict] = []
        self.fetched_at = 0.0
        self.tasks: list[dict] = []
        self.tasks_fetched_at = 0.0
        self.seen: set = set()
        self._stop = threading.Event()

    # ----- state (last morning brief date) -----
    def _last_brief(self) -> str:
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8")).get("last_brief", "")
        except Exception:
            return ""

    def _set_last_brief(self, day: str):
        try:
            self.state_path.write_text(json.dumps({"last_brief": day}), encoding="utf-8")
        except Exception:
            log.exception("could not save briefings state")

    # ----- one step of the loop (tests call this directly) -----
    def tick(self) -> list[str]:
        said = []
        now = self.now_fn()
        for part in (self._morning, self._headsup, self._clickup_headsup):
            try:
                said += part(now)
            except Exception:
                log.exception("briefing step failed")
        for text in said:
            try:
                self.announce(text)
            except Exception:
                log.exception("announce failed")
        return said

    def _morning(self, now) -> list[str]:
        if not self.cfg.get("morning_brief"):
            return []
        hm = parse_clock(self.cfg.get("morning_brief_time") or "")
        if not hm:
            return []
        target = now.replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)
        today = now.date().isoformat()
        if not target <= now < target + dt.timedelta(minutes=BRIEF_WINDOW_MIN) or self._last_brief() == today:
            return []
        self._set_last_brief(today)
        text = self.brief_fn(self.cfg, now.replace(tzinfo=None))
        return [text] if text else []

    def _headsup(self, now) -> list[str]:
        if not self.cfg.get("calendar_headsup") or not gcal.available(self.cfg):
            return []
        if time.monotonic() - self.fetched_at >= CALENDAR_REFRESH_S or not self.fetched_at:
            self.fetched_at = time.monotonic()
            try:
                self.events = self.fetch_events(now)
            except Exception as e:
                log.info("calendar heads-up fetch skipped: %s", type(e).__name__)
        lead = self._lead("calendar_headsup_minutes", 10)
        out = []
        for ev, mins in gcal.due_headsups(self.events, now, lead, self.seen):
            self.seen.add(ev["key"])
            out.append(gcal.headsup_text(ev, mins))
        self._trim_seen()
        return out

    def _clickup_headsup(self, now) -> list[str]:
        if not self.cfg.get("clickup_headsup") or not cu.available(self.cfg):
            return []
        lead = self._lead("clickup_headsup_minutes", 30)
        if time.monotonic() - self.tasks_fetched_at >= CALENDAR_REFRESH_S or not self.tasks_fetched_at:
            self.tasks_fetched_at = time.monotonic()
            try:
                self.tasks = self.fetch_tasks(now, lead)
            except Exception as e:
                log.info("ClickUp heads-up fetch skipped: %s", type(e).__name__)
        out = []
        for task, mins in gcal.due_headsups(self.tasks, now, lead, self.seen):
            self.seen.add(task["key"])
            out.append(cu.headsup_text(task, mins))
        self._trim_seen()
        return out

    def _lead(self, key, default) -> int:
        try:
            return max(1, min(120, int(self.cfg.get(key, default))))
        except (TypeError, ValueError):
            return default

    def _trim_seen(self):
        if len(self.seen) > 500:
            self.seen = {e["key"] for e in self.events + self.tasks}

    # ----- background loop -----
    def start(self):
        threading.Thread(target=self._run, name="jarvis-briefings", daemon=True).start()

    def _run(self):
        while not self._stop.wait(TICK_S):
            self.tick()

    def stop(self):
        self._stop.set()


# Words that point to get_morning_brief; a request only describes the tools whose topic matches.
TOPICS = [("brief", r"brief|briefing|rundown|run\s+down|catch\s+me\s+up|morning\s+report|daily\s+report|"
                    r"what's\s+(?:on\s+)?(?:for\s+)?today|my\s+day", ["get_morning_brief"])]


def make_get_morning_brief(cfg, brief_fn=None, now_fn=None):
    """The voice/text request for the brief. Works whatever cfg["morning_brief"] says."""
    brief_fn = brief_fn or _default_brief
    now_fn = now_fn or dt.datetime.now

    def get_morning_brief() -> dict:
        try:
            text = brief_fn(cfg, now_fn())
        except Exception:
            log.exception("morning brief on request failed")
            return {"error": "I couldn't put the brief together just now."}
        return {"brief": text, "note": "Say this brief to the user as it is (it is already short)."}
    return get_morning_brief


def register(reg: Registry, cfg: dict) -> Briefings:
    reg.register(Tool(
        name="get_morning_brief", side_effect=False, brings_data=True,
        description="The user's morning/daily brief: a greeting, today's weather for the home city, and "
                    "today's Calendar events and ClickUp tasks if those are set up. Use it when the user asks "
                    "for their brief, briefing or rundown, at any time of day.",
        handler=make_get_morning_brief(cfg),
        module="pc", visual=False,
    ))
    b = Briefings(cfg, lambda text: reg.announce(text))
    b.start()          # cheap: it does nothing until a setting is turned on
    return b
