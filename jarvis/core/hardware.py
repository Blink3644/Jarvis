"""What this PC has (graphics cards, video memory, RAM, processor threads), and rough speed estimates for the
options that run AI on this PC: the local backup brain and writing out PC audio.

Estimates come from simple rules of thumb (below), so they are labelled "rough". Once a feature has really
run on this PC, the measured numbers (saved in %APPDATA%/Jarvis/perf.json) replace the guess.

Video memory comes from the display driver's registry key (HardwareInformation.qwMemorySize), because
Win32_VideoController.AdapterRAM stops at 4 GB. No admin rights needed. Off Windows everything is empty.
"""
import json
import logging
import os
import re
import sys
import time
from dataclasses import dataclass, field

from . import paths

log = logging.getLogger(__name__)

DISPLAY_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
SKIP_ADAPTERS = ("basic render", "basic display", "remote", "virtual", "parsec", "displaylink", "citrix",
                 "meta virtual", "idd", "hyper-v")


@dataclass
class Gpu:
    name: str
    vram_gb: float = 0.0

    @property
    def vendor(self) -> str:
        n = self.name.lower()
        if any(w in n for w in ("nvidia", "geforce", "rtx", "quadro", "tesla")):
            return "nvidia"
        if any(w in n for w in ("radeon", "amd", "firepro")):
            return "amd"
        if "intel" in n or re.search(r"\barc\b", n):
            return "intel"
        return "other"

    @property
    def discrete(self) -> bool:
        """A real graphics card (not a chip built into the processor)."""
        n = self.name.lower()
        if self.vendor == "intel":
            return bool(re.search(r"\barc(\(tm\))?\s+[ab]\d{3}", n))   # Arc A770 / B580; "Arc Graphics" is built in
        if self.vendor == "amd":
            return bool(re.search(r"\b(rx|pro w|pro v|vega|fury|r9|r7)\b", n)) and self.vram_gb >= 2
        if self.vendor == "nvidia":
            return self.vram_gb >= 1.5 or self.vram_gb == 0
        return False


@dataclass
class PC:
    gpus: list = field(default_factory=list)
    ram_gb: float = 0.0
    threads: int = 4

    @property
    def gpu(self) -> Gpu | None:
        """The graphics card AI would run on: the discrete card with the most video memory."""
        cards = [g for g in self.gpus if g.discrete]
        return max(cards, key=lambda g: g.vram_gb) if cards else None


def _reg_size(value) -> float:
    if isinstance(value, int):
        return value / 1024 ** 3
    if isinstance(value, (bytes, bytearray)) and value:
        return int.from_bytes(bytes(value[:8]), "little") / 1024 ** 3
    return 0.0


def windows_gpus() -> list:
    if sys.platform != "win32":
        return []
    import winreg
    out = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, DISPLAY_CLASS)
    except OSError:
        log.warning("could not open the display adapters key", exc_info=True)
        return []
    with root:
        for i in range(winreg.QueryInfoKey(root)[0]):
            try:
                sub = winreg.EnumKey(root, i)
                if not sub.isdigit():
                    continue
                with winreg.OpenKey(root, sub) as k:
                    name = str(winreg.QueryValueEx(k, "DriverDesc")[0]).strip()
                    size = 0.0
                    for v in ("HardwareInformation.qwMemorySize", "HardwareInformation.MemorySize"):
                        try:
                            size = _reg_size(winreg.QueryValueEx(k, v)[0])
                        except OSError:
                            continue
                        if size:
                            break
            except OSError:
                continue
            if name and not any(s in name.lower() for s in SKIP_ADAPTERS) \
                    and not any(g.name == name for g in out):
                out.append(Gpu(name, round(size, 1)))
    return out


def detect() -> PC:
    try:
        import psutil
        ram = psutil.virtual_memory().total / 1024 ** 3
    except Exception:
        ram = 0.0
    try:
        gpus = windows_gpus()
    except Exception:
        log.exception("could not list graphics cards")
        gpus = []
    pc = PC(gpus, round(ram, 1), os.cpu_count() or 4)
    log.info("this PC: %s, %.0f GB RAM, %d threads",
             ", ".join(f"{g.name} ({g.vram_gb:g} GB)" for g in gpus) or "no graphics card found", pc.ram_gb,
             pc.threads)
    return pc


_cached: PC | None = None


def this_pc() -> PC:
    global _cached
    if _cached is None:
        _cached = detect()
    return _cached


def describe(pc: PC) -> str:
    g = pc.gpu
    if g:
        return f"{g.name}, {g.vram_gb:g} GB video memory" if g.vram_gb else g.name
    return f"no graphics card that AI can use, {pc.threads} processor threads, {pc.ram_gb:.0f} GB RAM"


# ------------------------------------------------------------------ measured numbers (perf.json)
def _perf_path():
    return paths.data_dir() / "perf.json"


def measured(kind: str) -> dict:
    try:
        return json.loads(_perf_path().read_text(encoding="utf-8")).get(kind) or {}
    except Exception:
        return {}


def save_measured(kind: str, values: dict) -> None:
    try:
        p = _perf_path()
        data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        data[kind] = {**values, "at": time.strftime("%Y-%m-%d")}
        p.write_text(json.dumps(data), encoding="utf-8")
    except Exception:
        log.exception("could not save perf.json")


# ------------------------------------------------------------------ local backup brain
# (Ollama tag, name to show, download GB, billions of parameters). Qwen 3.5 calls tools well for its size and
# can see pictures, so in-game questions with a screenshot can use it too. Sizes from ollama.com/library/qwen3.5
# (checked 2026-12-06).
BRAIN_MODELS = {
    "big": ("qwen3.5:9b", "Qwen 3.5 9B", 6.6, 9.0),
    "medium": ("qwen3.5:4b", "Qwen 3.5 4B", 3.4, 4.0),
    "small": ("qwen3.5:2b", "Qwen 3.5 2B", 2.7, 2.0),
}
PROMPT_TOKENS = 2000      # a typical Jarvis request: instructions + the skills picked for the question
REPLY_TOKENS = 60         # a short spoken answer
CPU_BANDWIDTH = 40.0      # GB/s, ordinary dual-channel memory


@dataclass
class BrainPlan:
    model: str = ""            # Ollama tag; "" = this PC can't run it
    label: str = ""
    download_gb: float = 0.0
    on_gpu: bool = False
    seconds: float = 0.0       # per answer, once loaded
    first_seconds: float = 0.0  # the first answer after it was unloaded (loading the model)
    measured: bool = False


def _gpu_bandwidth(g: Gpu) -> float:
    """Rough memory speed (GB/s) from video memory size: bigger cards are faster cards, mostly."""
    return max(150.0, min(1000.0, 45.0 * (g.vram_gb or 4)))


def speeds(pc: PC, params_b: float, size_gb: float) -> tuple[float, float, bool]:
    """(prompt tokens/s, reply tokens/s, on the graphics card?) as a rough guess."""
    g = pc.gpu
    if g and g.vram_gb >= size_gb + 1.5:
        bw = _gpu_bandwidth(g)
        return 15 * bw / params_b, 0.55 * bw / size_gb, True
    return pc.threads * 50 / params_b, 0.55 * CPU_BANDWIDTH / size_gb, False


def answer_seconds(prompt_tps: float, reply_tps: float) -> float:
    return PROMPT_TOKENS / max(prompt_tps, 1) + REPLY_TOKENS / max(reply_tps, 0.1)


def plan_brain(pc: PC, measured_values: dict | None = None) -> BrainPlan:
    g = pc.gpu
    if g and g.vram_gb >= 10:
        size = "big"
    elif g and g.vram_gb >= 6:
        size = "medium"
    elif pc.ram_gb >= 16 or not pc.ram_gb:
        size = "medium"
    elif pc.ram_gb >= 8:
        size = "small"
    else:
        return BrainPlan()
    tag, label, gb, params = BRAIN_MODELS[size]
    pp, tg, on_gpu = speeds(pc, params, gb)
    plan = BrainPlan(tag, label, gb, on_gpu, answer_seconds(pp, tg))
    plan.first_seconds = plan.seconds + gb / 1.5 + 2
    m = measured_values or {}
    if m.get("model") == tag and m.get("prompt_tps") and m.get("reply_tps"):
        plan.seconds = answer_seconds(m["prompt_tps"], m["reply_tps"])
        plan.first_seconds = plan.seconds + float(m.get("load_s") or 0)
        plan.on_gpu = bool(m.get("on_gpu", plan.on_gpu))
        plan.measured = True
    return plan


def _secs(s: float) -> str:
    return f"{s:.0f}" if s >= 10 else f"{max(s, 0.5):.1f}".rstrip("0").rstrip(".")


def verdict(seconds: float) -> str:
    if seconds <= 3:
        return "Quick: about as fast as the online AIs."
    if seconds <= 8:
        return "Fine: a little slower than the online AIs."
    if seconds <= 20:
        return "Slow: fine as an emergency backup."
    return "Very slow on this PC: only worth it if you often have no internet."


def brain_estimate_text(pc: PC, measured_values: dict | None = None) -> str:
    plan = plan_brain(pc, measured_values)
    if not plan.model:
        return (f"This PC ({describe(pc)}) doesn't have enough memory for a local brain. "
                "It needs at least 8 GB of RAM.")
    where = "on your graphics card" if plan.on_gpu else "on your processor"
    how = "Measured on this PC" if plan.measured else "Rough estimate for this PC"
    return (f"{how} ({describe(pc)}): {plan.label} {where}, about {_secs(plan.seconds)} s per answer "
            f"({_secs(plan.first_seconds)} s for the first one after a break). {verdict(plan.seconds)} "
            f"Download: {plan.download_gb:g} GB.")


# ------------------------------------------------------------------ writing out PC audio on this PC
GPU_SECONDS_PER_WINDOW = 0.6       # Whisper large-v3-turbo on DirectML, per 30 s of audio (RX 7900 XT: 0.3-0.6)
CPU_SECONDS_PER_AUDIO_SECOND = {"base.en": 0.06, "small.en": 0.18}     # at 8 processor threads


def listen_seconds(pc: PC, cfg: dict, audio_s: float, measured_values: dict | None = None) -> tuple[float, bool]:
    """(seconds to write out audio_s of PC audio, measured?)"""
    gpu = bool(cfg.get("stt_gpu")) and pc.gpu is not None
    m = measured_values or {}
    if m.get("engine") == ("gpu" if gpu else "cpu") and m.get("s_per_audio_s"):
        return m["s_per_audio_s"] * audio_s, True
    if gpu:
        return GPU_SECONDS_PER_WINDOW * max(1, -(-audio_s // 30)), False
    per = CPU_SECONDS_PER_AUDIO_SECOND.get(cfg.get("stt_model", "base.en"), 0.06)
    return per * audio_s * 8 / max(pc.threads, 1), False


def listen_estimate_text(pc: PC, cfg: dict, measured_values: dict | None = None) -> str:
    audio_s = float(cfg.get("listen_default_s") or 15)
    s, real = listen_seconds(pc, cfg, audio_s, measured_values)
    gpu = bool(cfg.get("stt_gpu")) and pc.gpu is not None
    engine = "your graphics card" if gpu else "your processor"
    how = "Measured on this PC" if real else "Rough estimate for this PC"
    tip = "" if gpu or not pc.gpu else " Turning on \"Use graphics card for speech\" (Voice page) makes it more accurate."
    return (f"{how}: about {_secs(s)} s on {engine} to write out {audio_s:g} seconds of PC audio.{tip}")
