"""Make my own wake word: everything Jarvis does by itself after the user types a phrase and clicks Start.

1. Once: build the training kit in %APPDATA%/Jarvis/wake_training (its own Python 3.11 through uv, PyTorch for
   the processor, openWakeWord's training code). It never touches Jarvis's own packages.
2. Run worker.py in that Python as a low-priority background process (games keep the CPU), read its progress.
3. Copy the finished model into the wake words folder and switch to it.

A stopped run (Jarvis closed, PC restarted) carries on where it left off the next time Jarvis starts.
Hardware: runs on the processor, no graphics card needed (see NOTES.md "Make my own wake word" for why).
"""
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from jarvis.core import paths

log = logging.getLogger(__name__)
HERE = Path(__file__).resolve().parent
UV = "uv==0.13.13"
KIT_PYTHON = "3.11"          # speechbrain 0.5 / acoustics (openWakeWord's training stack) need numpy 1.x
# Checked together 2026-12-06 (a full test run, see NOTES.md). torch from PyPI is the processor build on Windows.
PACKAGES = [
    "torch==2.8.0", "torchaudio==2.8.0", "openwakeword==0.6.0", "onnxruntime==1.32.0", "onnx==1.23.2",
    "numpy==1.26.4", "scipy==1.14.1", "scikit-learn==1.9.1", "speechbrain==0.5.14", "audiomentations==0.33.0",
    "torch-audiomentations==0.11.0", "acoustics==0.2.6", "pronouncing==0.2.0", "mutagen==1.47.0",
    "torchinfo==1.8.0", "torchmetrics==1.2.0", "piper-tts==1.3.0", "webrtcvad-wheels==2.0.14.post1",
    "soundfile==0.14.0", "huggingface-hub==2.6.0", "pyarrow==26.0.1", "pyyaml==6.0.4", "tqdm==4.70.1",
    "requests==2.34.2", "setuptools==80.10.2",
]
KIT_VERSION = 1              # bump when PACKAGES change, so the kit is rebuilt
NEED_FREE_GB = 30            # DOWNLOAD_GB once, plus the training files
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
BELOW_NORMAL = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)

# Share of the whole job each stage takes (measured on a processor-only run), for one smooth progress bar.
STAGES = [("setup", "Setting up the training kit", 0.04), ("download", "Downloading the training kit", 0.20),
          ("voices", "Making practice voices", 0.16), ("near_misses", "Making sound-alike phrases", 0.10),
          ("features", "Preparing the practice clips", 0.25), ("training", "Training", 0.22),
          ("testing", "Testing it", 0.03)]
STAGE_INDEX = {s: i for i, (s, _, _) in enumerate(STAGES)}


def home() -> Path:
    return paths.sub("wake_training")


# Measured 2026-12-06 on a 4-core processor (cloud test PC, full-size settings): see NOTES.md.
CPU_HOURS_4_CORES = 2.0      # 4 cores; downloads not included (they depend on the internet speed)
DOWNLOAD_GB = 20


def estimate_hours(cores: int | None = None) -> float:
    """Rough hours for one wake word on this PC's processor (more cores = faster, up to about 16)."""
    cores = max(2, min(16, cores or os.cpu_count() or 4))
    return CPU_HOURS_4_CORES * (4 / cores) ** 0.7


def estimate_lines(cores: int | None = None) -> list[str]:
    """The info box on the first page: how long, on what hardware, and the one-time download."""
    h = estimate_hours(cores)
    when = "about 1 hour" if h < 1.3 else f"about {round(h)} hours" if h < 5 else "overnight"
    return [f"Takes {when} on this PC, on the processor (no graphics card needed).",
            f"First time only: downloads about {DOWNLOAD_GB} GB. You can keep using Jarvis meanwhile, "
            "and it carries on if you close Jarvis or restart."]


def model_name(phrase: str) -> str:
    """'Hey, Computer!' -> 'hey_computer' (also the model's file name)."""
    words = re.findall(r"[a-z0-9]+", (phrase or "").lower())
    return "_".join(words)[:40] or "wake_word"


def check_phrase(phrase: str) -> str | None:
    """None if the phrase is fine to train, else a short reason."""
    words = re.findall(r"[a-zA-Z']+", phrase or "")
    if not words:
        return "Type the words you want to say, for example \"hey computer\"."
    if re.search(r"[0-9]", phrase):
        return "Write numbers as words (\"two\", not \"2\")."
    if len(words) > 5:
        return "Keep it to five words or fewer."
    if len("".join(words)) < 6:
        return "That's very short and would wake Jarvis by mistake. Use two or three words."
    return None


def free_gb(path: Path) -> float:
    path.mkdir(parents=True, exist_ok=True)
    return shutil.disk_usage(path).free / 1e9


def overall(stage: str, done=0, total=0) -> float:
    """0..1 across every stage, from the worker's (stage, done, total)."""
    if stage == "finished":
        return 1.0
    i = STAGE_INDEX.get(stage)
    if i is None:
        return 0.0
    before = sum(w for _, _, w in STAGES[:i])
    part = (done / total) if total else 0.0
    return min(1.0, before + STAGES[i][2] * max(0.0, min(1.0, part)))


def time_left(frac: float, elapsed_s: float) -> str:
    """'About 35 minutes left' once there's enough progress to guess from."""
    if frac < 0.05 or elapsed_s < 60:
        return "Working out how long it will take..."
    left = elapsed_s * (1 - frac) / frac / 60
    if left < 2:
        return "Almost done"
    if left < 90:
        return f"About {int(round(left / 5) * 5) or 5} minutes left"
    return f"About {left / 60:.1f} hours left".replace(".0 hours", " hours")


def stage_lines(stage: str) -> list[tuple[str, str]]:
    """[(state, text)] for the window: state is 'done', 'now' or 'todo'."""
    i = STAGE_INDEX.get(stage, len(STAGES) if stage == "finished" else 0)
    return [("done" if j < i else "now" if j == i else "todo", text) for j, (_, text, _) in enumerate(STAGES)]


@dataclass
class Status:
    phrase: str = ""
    stage: str = "idle"           # idle, a STAGES key, finished, failed, stopped
    frac: float = 0.0
    note: str = ""
    error: str = ""
    model: str = ""
    report: dict = field(default_factory=dict)
    started: float = 0.0

    @property
    def running(self) -> bool:
        return self.stage not in ("idle", "finished", "failed", "stopped")


def _base_python() -> str:
    base = Path(getattr(sys, "_base_executable", sys.executable))
    console = base.with_name("python.exe")
    return str(console if console.exists() else base)


def _scripts(venv: Path) -> Path:
    return venv / ("Scripts" if os.name == "nt" else "bin")


def kit_python() -> Path:
    return _scripts(home() / "venv") / ("python.exe" if os.name == "nt" else "python")


def kit_ready() -> bool:
    try:
        return json.loads((home() / "kit.json").read_text()).get("version") == KIT_VERSION and kit_python().exists()
    except Exception:
        return False


def _run(cmd, env=None):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env=env,
                       creationflags=NO_WINDOW | BELOW_NORMAL)
    if r.returncode:
        log.warning("wake training setup: %s failed:\n%s", cmd[:3], (r.stdout + r.stderr)[-3000:])
        raise RuntimeError(f"setting up the training kit failed ({Path(str(cmd[0])).name})")
    return r


def build_kit():
    """Its own Python 3.11 (uv downloads it into our folder) with the training packages. Slow, call from a thread."""
    h = home()
    tools = h / "tools"
    tpy = _scripts(tools) / ("python.exe" if os.name == "nt" else "python")
    if not tpy.exists():
        _run([_base_python(), "-m", "venv", tools])
    _run([tpy, "-m", "pip", "install", "-q", "--disable-pip-version-check", UV])
    uv = _scripts(tools) / ("uv.exe" if os.name == "nt" else "uv")
    env = dict(os.environ, UV_PYTHON_INSTALL_DIR=str(h / "python"), UV_CACHE_DIR=str(h / "uv_cache"))
    shutil.rmtree(h / "venv", ignore_errors=True)
    _run([uv, "venv", "-q", "--python-preference", "only-managed", "-p", KIT_PYTHON, h / "venv"], env)
    _run([uv, "pip", "install", "-q", "--python", kit_python(), *PACKAGES], env)
    shutil.rmtree(h / "uv_cache", ignore_errors=True)        # a few GB of downloads we no longer need
    (h / "kit.json").write_text(json.dumps({"version": KIT_VERSION, "packages": PACKAGES}))


class Trainer:
    """One training at a time. `on_change(status)` is called from a background thread."""

    def __init__(self, on_change=None, on_done=None):
        self.on_change = on_change or (lambda s: None)
        self.on_done = on_done or (lambda s: None)
        self.status = Status()
        self.proc = None
        self.thread = None
        self._stop = False

    # ---- saved state, so a run survives a restart
    @staticmethod
    def state_file() -> Path:
        return home() / "current.json"

    def unfinished(self) -> dict | None:
        try:
            st = json.loads(self.state_file().read_text())
            return st if st.get("phrase") else None
        except Exception:
            return None

    def start(self, phrase: str, my_voice: Path | None = None):
        if self.status.running:
            return
        phrase = " ".join((phrase or "").lower().split())
        self.state_file().write_text(json.dumps({"phrase": phrase, "my_voice": str(my_voice or "")}))
        self._stop = False
        self.status = Status(phrase=phrase, stage="setup", started=time.monotonic())
        self._changed()
        self.thread = threading.Thread(target=self._run, args=(phrase, my_voice), name="wake-train", daemon=True)
        self.thread.start()

    def resume(self):
        st = self.unfinished()
        if st and not self.status.running:
            log.info("carrying on with the wake word %r", st["phrase"])
            self.start(st["phrase"], Path(st["my_voice"]) if st.get("my_voice") else None)

    def stop(self):
        """Stop and forget the run (its downloads stay for next time)."""
        self._stop = True
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
        self.state_file().unlink(missing_ok=True)
        if self.status.running:
            self.status.stage = "stopped"
            self._changed()

    def close(self):
        """Jarvis is quitting: stop the process but keep the run, to carry on next time."""
        self._stop = True
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    def _changed(self):
        try:
            self.on_change(self.status)
        except Exception:
            log.debug("wake training status callback failed", exc_info=True)

    def _set(self, stage, done=0, total=0, note=""):
        self.status.stage = stage
        self.status.frac = max(self.status.frac, overall(stage, done, total))
        self.status.note = note
        self._changed()

    def _run(self, phrase, my_voice):
        s = self.status
        try:
            if free_gb(home()) < NEED_FREE_GB and not (home() / "assets" / "validation_set_features.npy").exists():
                raise RuntimeError(f"needs about {NEED_FREE_GB} GB free on the drive Jarvis's settings are on")
            if not kit_ready():
                self._set("setup", 0, 1)
                build_kit()
            if self._stop:
                return
            work = home() / "runs" / model_name(phrase)
            cmd = [kit_python(), HERE / "worker.py", "--phrase", phrase, "--work", work,
                   "--assets", home() / "assets"]
            if my_voice and Path(my_voice).exists():
                cmd += ["--my-voice", my_voice]
            log_path = home() / "training.log"
            with open(log_path, "a", encoding="utf-8") as errlog:
                self.proc = subprocess.Popen([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=errlog,
                                             text=True, creationflags=NO_WINDOW | BELOW_NORMAL)
                result = None
                for line in self.proc.stdout:
                    try:
                        msg = json.loads(line)
                    except ValueError:
                        continue
                    if msg.get("stage") in ("finished", "failed"):
                        result = msg
                    else:
                        self._set(msg.get("stage", s.stage), msg.get("done", 0), msg.get("total", 0),
                                  msg.get("msg", ""))
                self.proc.wait()
            if self._stop:
                return
            if not result or result["stage"] == "failed":
                raise RuntimeError((result or {}).get("msg") or "the training stopped unexpectedly")
            self._set("testing", 1, 1)
            s.model = install_model(Path(result["model"]), phrase)
            s.report = result.get("report") or {}
            self.state_file().unlink(missing_ok=True)
            shutil.rmtree(work, ignore_errors=True)            # the practice clips (GBs); the kit stays
            s.stage, s.frac = "finished", 1.0
            log.info("wake word %r trained: %s", phrase, s.report)
            self._changed()
            self.on_done(s)
        except Exception as e:
            if self._stop:
                return
            log.exception("wake word training failed")
            s.stage, s.error = "failed", str(e)
            self._changed()
            self.on_done(s)


def install_model(src: Path, phrase: str) -> str:
    """Copy the trained model into the wake words folder (after the usual checks); returns its file name."""
    from jarvis.core.voice import wakewords
    problem = wakewords.check_onnx(src)
    if problem:
        raise RuntimeError(f"the trained model didn't pass its check: {problem}")
    name = model_name(phrase) + ".onnx"
    shutil.copy(src, wakewords.folder() / name)
    return name
