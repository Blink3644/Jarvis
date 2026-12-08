"""Local backup brain: one click sets up Ollama with a model that fits this PC, and puts it last in the AI list.

It only answers when the online AIs above it fail (out of requests, no internet, server down), so it never
slows normal answers. After each answer the model is unloaded again a minute later, so a game gets its video
memory back. Everything talks to Ollama on this PC (http://localhost:11434), nothing leaves the PC.

Ollama facts this relies on (docs.ollama.com, checked 2026-12-06):
- Windows installer installs per user, no admin; AMD Radeon RX 6800+/7000/9000 run on ROCm, other cards on
  Vulkan, and with no usable card it runs on the processor (so the CPU fallback is Ollama's own).
- Under 24 GB of video memory Ollama defaults to a 4k context, too small for Jarvis's skills list, so we
  create our own model name with num_ctx set (POST /api/create {"from", "parameters"}).
- Thinking is switched off per request (reasoning_effort "none" on /v1, "think": false on /api/generate):
  a spoken answer doesn't need it and it would add seconds.
- POST /api/chat with no messages and keep_alive 0 unloads a model.
"""
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from . import hardware, providers

log = logging.getLogger(__name__)

HOST = "http://localhost:11434"
MODEL_NAME = "jarvis-local"         # our copy of the picked model, with a big enough context
CONTEXT = 12288
UNLOAD_AFTER_S = 60
NO_WINDOW = 0x08000000
INSTALLER_URL = "https://ollama.com/download/OllamaSetup.exe"
WINGET_ID = "Ollama.Ollama"


class SetupError(Exception):
    """A plain message for the person (details are in the log)."""


def _call(path, body=None, timeout=10.0, host=HOST):
    req = urllib.request.Request(host + path, data=json.dumps(body).encode() if body is not None else None,
                                 method="POST" if body is not None else "GET",
                                 headers={"Content-Type": "application/json", "User-Agent": "Jarvis"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def _stream(path, body, on_line, timeout=60.0):
    req = urllib.request.Request(HOST + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "Jarvis"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for raw in r:
            if raw.strip():
                msg = json.loads(raw)
                if msg.get("error"):
                    raise SetupError(f"Ollama said: {msg['error']}")
                on_line(msg)


def is_running() -> bool:
    try:
        return bool(_call("/api/version", timeout=2).get("version"))
    except Exception:
        return False


def exe_path() -> Path | None:
    found = shutil.which("ollama")
    if found:
        return Path(found)
    p = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
    return p if p.exists() else None


def has_model(name: str) -> bool:
    try:
        tags = _call("/api/tags").get("models") or []
    except Exception:
        return False
    return any(m.get("name") in (name, f"{name}:latest") or m.get("model") in (name, f"{name}:latest")
               for m in tags)


def install(progress) -> None:
    """Install Ollama for this Windows user: winget first, else Ollama's own installer, silently."""
    if sys.platform != "win32":
        raise SetupError("Setting up the local brain only works on Windows.")
    progress("Installing Ollama (the program that runs the local brain)...", None)
    if shutil.which("winget"):
        r = subprocess.run(["winget", "install", "--id", WINGET_ID, "-e", "--silent",
                            "--accept-package-agreements", "--accept-source-agreements"],
                           capture_output=True, text=True, timeout=900, creationflags=NO_WINDOW)
        log.info("winget install Ollama: exit %s %s", r.returncode, (r.stdout or "")[-400:])
        if exe_path():
            return
    progress("Downloading Ollama's installer...", None)
    target = Path(tempfile.gettempdir()) / "OllamaSetup.exe"
    urllib.request.urlretrieve(INSTALLER_URL, target)
    r = subprocess.run([str(target), "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES"],
                       capture_output=True, timeout=900, creationflags=NO_WINDOW)
    log.info("OllamaSetup.exe exit %s", r.returncode)
    if not exe_path():
        raise SetupError("Ollama didn't install. Install it from ollama.com, then click Set up again.")


def start() -> None:
    if is_running():
        return
    exe = exe_path()
    if not exe:
        raise SetupError("I can't find Ollama. Install it from ollama.com, then click Set up again.")
    subprocess.Popen([str(exe), "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=NO_WINDOW | 0x00000008)    # DETACHED_PROCESS: keeps running after Jarvis
    for _ in range(60):
        if is_running():
            return
        time.sleep(0.5)
    raise SetupError("Ollama didn't start. Restart your PC, then click Set up again.")


def pull(model: str, progress) -> None:
    state = {"last": 0.0}

    def line(msg):
        total, done = msg.get("total"), msg.get("completed")
        if total and done is not None:
            if time.monotonic() - state["last"] > 0.5:
                state["last"] = time.monotonic()
                progress(f"Downloading the brain: {done / 1024 ** 3:.1f} of {total / 1024 ** 3:.1f} GB",
                         done / total)
        elif msg.get("status"):
            log.info("ollama pull %s: %s", model, msg["status"])
    _stream("/api/pull", {"model": model}, line, timeout=120)


def create(base: str) -> None:
    _call("/api/create", {"model": MODEL_NAME, "from": base, "parameters": {"num_ctx": CONTEXT},
                          "stream": False}, timeout=120)


BENCH_PROMPT = ("You are a helpful voice assistant. Answer in one short sentence.\n"
                + "Background notes: " + " ".join(f"note {i}: the user likes tidy answers." for i in range(150))
                + "\nQuestion: what is a good name for a pet goldfish?")


def benchmark(model: str = MODEL_NAME) -> dict:
    """One real answer, timed by Ollama itself (durations are in nanoseconds)."""
    unload(model)
    r = _call("/api/generate", {"model": model, "prompt": BENCH_PROMPT, "stream": False, "think": False,
                                "options": {"num_predict": hardware.REPLY_TOKENS}}, timeout=600)
    ns = 1e9
    pp = r.get("prompt_eval_count", 0) / max(r.get("prompt_eval_duration", 0) / ns, 1e-3)
    tg = r.get("eval_count", 0) / max(r.get("eval_duration", 0) / ns, 1e-3)
    on_gpu = None
    try:
        for m in _call("/api/ps").get("models") or []:
            if m.get("name", "").startswith(model):
                on_gpu = (m.get("size_vram") or 0) >= 0.5 * (m.get("size") or 1)
    except Exception:
        pass
    return {"prompt_tps": round(pp, 1), "reply_tps": round(tg, 1),
            "load_s": round(r.get("load_duration", 0) / ns, 1), "on_gpu": on_gpu}


def unload(model: str = MODEL_NAME, host: str = HOST) -> None:
    try:
        _call("/api/chat", {"model": model, "messages": [], "keep_alive": 0}, timeout=10, host=host)
    except Exception:
        log.debug("unload %s failed", model, exc_info=True)


_timers: dict = {}
_lock = threading.Lock()


def schedule_unload(base_url: str, model: str, after_s: float = UNLOAD_AFTER_S) -> None:
    """Unload the model after a quiet minute (each answer restarts the countdown)."""
    host = base_url.rstrip("/").removesuffix("/v1")
    with _lock:
        old = _timers.pop((host, model), None)
        if old:
            old.cancel()
        t = threading.Timer(after_s, unload, args=(model, host))
        t.daemon = True
        _timers[(host, model)] = t
        t.start()


# ------------------------------------------------------------------ the provider list entry
def make_entry(existing_ids=(), images: bool = True) -> dict:
    e = providers.new_entry("ollama", existing_ids)
    e.update({"name": "Local brain (this PC)", "models": [MODEL_NAME], "images": images,
              "local_brain": True, "reasoning_effort": "none", "timeout_s": 120})
    return e


def with_local_brain(provider_list: list) -> list:
    """The list with the local brain enabled at the bottom (moved there if it was already in the list)."""
    others = [e for e in provider_list if not e.get("local_brain")]
    old = next((e for e in provider_list if e.get("local_brain")), None)
    entry = {**(old or make_entry({e["id"] for e in others})), "enabled": True, "models": [MODEL_NAME]}
    return others + [entry]


def is_set_up(cfg: dict) -> bool:
    return any(e.get("local_brain") and e.get("enabled", True) for e in cfg.get("providers") or [])


def setup(progress, pc=None) -> dict:
    """Install Ollama if needed, download the model that fits this PC, make our model, and time one answer.
    progress(text, fraction or None) is called from this thread. Returns the measured speeds."""
    pc = pc or hardware.this_pc()
    plan = hardware.plan_brain(pc)
    if not plan.model:
        raise SetupError("This PC doesn't have enough memory for a local brain (it needs 8 GB of RAM or more).")
    if not is_running():
        if not exe_path():
            install(progress)
        progress("Starting Ollama...", None)
        start()
    if not has_model(plan.model):
        progress(f"Downloading the brain ({plan.download_gb:g} GB). You can keep using your PC.", 0.0)
        pull(plan.model, progress)
    progress("Getting the brain ready...", None)
    create(plan.model)
    progress("Timing one answer on this PC...", None)
    m = {"model": plan.model, **benchmark(MODEL_NAME)}
    unload(MODEL_NAME)
    hardware.save_measured("brain", m)
    log.info("local brain ready: %s", m)
    return m
