"""Jamaican voice: Meta's MMS Jamaican Creole model (facebook/mms-tts-jam, CC-BY-NC-4.0), run as ONNX.

The ONNX copy is `Phoonnx/vits-jam-mms-graphemes` on Hugging Face (114 MB, downloaded on first use into
%APPDATA%/Jarvis/models/jamaican). It runs on onnxruntime, which Jarvis already has, so no PyTorch.
This is step 1 of docs/voice_research/jamaican_recipe.py with its "steadier" settings; the recipe's
step 3 (Chatterbox re-voicing, needs PyTorch) is not built in yet.

The model only knows lowercase a-z, space, ' and - in the phonetic spelling of its Bible training data,
so `to_mms_text` turns a reply into that: numbers to words, common English words respelled, the rest
dropped. Replies from the "jamaican" personality are already mostly in that spelling.
"""
import itertools
import logging
import re
import threading
import time

import numpy as np

from .. import paths

log = logging.getLogger(__name__)

VOICE_ID = "jamaican"                 # value of cfg["tts_voice"] that picks this voice
MODEL_REPO = "Phoonnx/vits-jam-mms-graphemes"
MODEL_FILES = ("model.onnx", "config.json")
MODEL_RATE = 16000
NOISE_SCALE = 0.4                     # recipe "STEADY": less wobble than the model's 0.667 / 0.8
NOISE_W = 0.5
LENGTH_SCALE = 1.0                    # 0.8-0.87 speaking rate did not help clarity (NOTES.md)

# Model character ids (config.json "phoneme_id_map"; blank "|" = 0 goes between and around every char).
CHAR_IDS = {"i": 1, "a": 2, "n": 3, "d": 4, "e": 5, "u": 6, "m": 7, "o": 8, "s": 9, "t": 10, "w": 11,
            "l": 12, "k": 13, "p": 14, "g": 15, "r": 16, "f": 17, "b": 18, "h": 19, "v": 20, "y": 21,
            "z": 22, "j": 23, "c": 24, "-": 26, "'": 27, " ": 28}
BLANK = 0

_ONES = ["zero", "wan", "tuu", "chrii", "fuor", "faiv", "siks", "sevn", "iet", "nain", "ten", "ilevn",
         "twelv", "tortiin", "fortiin", "fiftiin", "sikstiin", "sevntiin", "ietiin", "naintiin"]
_TENS = ["", "", "twenti", "torti", "fuorti", "fifti", "siksti", "sevnti", "ieti", "nainti"]

# Common English words the model would garble, in its spelling. Owner's picks (NOTES.md): keep "help"
# (not "elp") and "somting" (not "sopm"), "aks", "kwik".
RESPELL = {
    "the": "di", "this": "dis", "that": "dat", "these": "diiz", "those": "dem", "them": "dem",
    "they": "dem", "their": "dem", "there": "de", "here": "ya", "with": "wid", "without": "widout",
    "i": "mi", "i'm": "mi", "me": "mi", "my": "mi", "you": "yu", "your": "yu", "you're": "yu",
    "is": "a", "are": "a", "am": "a", "it's": "a", "it": "it", "to": "tu", "for": "fi",
    "and": "an", "of": "a", "what": "wa", "what's": "wa", "think": "tink", "thing": "ting",
    "things": "ting dem", "something": "somting", "nothing": "notn", "anything": "enitin",
    "everything": "evriting", "time": "taim", "timer": "taim-a", "timers": "taim-a dem",
    "minute": "minit", "minutes": "minits", "second": "sekan", "seconds": "sekan", "hour": "owa",
    "hours": "owa", "today": "tudeh", "tomorrow": "tumaro", "tonight": "tunait", "weather": "wedda",
    "check": "chek", "set": "set", "open": "opn", "close": "kluoz", "app": "ap-li-kie-shan",
    "apps": "ap-li-kie-shan dem",
    "ask": "aks", "quick": "kwik", "quickly": "kwik", "boss": "bas", "sir": "sa", "right": "rait",
    "now": "nau", "know": "nuo", "going": "gwaan", "want": "waan", "can": "kan", "can't": "kyaan",
    "don't": "duon", "not": "nat", "good": "gud", "morning": "maanin", "evening": "iivnin",
    "afternoon": "aftanuun", "night": "nait", "done": "don", "ready": "reddi", "volume": "volyum",
    "music": "myuuzik", "song": "song", "game": "giem", "games": "giem dem", "computer": "kompyuuta",
    "screen": "skriin", "percent": "pasent", "degrees": "digriiz", "degree": "digrii",
    "hello": "wa gwaan", "hi": "wa gwaan", "yes": "ye", "okay": "okie", "ok": "okie",
    "please": "pliiz", "thanks": "tanks", "thank": "tank", "three": "chrii", "great": "griet",
    # Tuned by ear on 2026-12-01 (NOTES.md "Jamaican voice research"). The AI also writes its own Patois
    # spellings, so the ones the model garbled ("taima", "aap", "nou", "redi") are mapped to the picks too.
    "taima": "taim-a", "taimer": "taim-a", "aap": "ap-li-kie-shan", "application": "ap-li-kie-shan",
    "applications": "ap-li-kie-shan dem", "aplikieshan": "ap-li-kie-shan", "nou": "nau",
    "redi": "reddi", "forty": "fuorti", "forti": "fuorti", "alarm": "alaam", "alarms": "alaam dem",
    "settings": "setinz peij", "setinz": "setinz peij", "update": "ap-deit", "updates": "ap-deit dem",
    "opdiet": "ap-deit",
    # Everyday written Patois (what the "jamaican" personality shows on screen) -> the model's spelling.
    "wah": "wa", "wha": "wa", "yuh": "yu", "yah": "ya", "nuh": "no", "nah": "na", "deh": "de",
    "seh": "se", "weh": "we", "whe": "we", "pon": "pan", "cyaan": "kyaan", "cyah": "kya", "likkle": "likl",
    "someting": "somting", "anyting": "enitin", "everyting": "evriting", "nutten": "notn", "nuttin": "notn",
    "jus": "jos", "just": "jos", "anytime": "enitaim", "mawnin": "maanin", "evenin": "iivnin",
    "aftanoon": "aftanuun", "inna": "ina", "bredda": "breda", "pickney": "pikni", "gimme": "gimi",
    "unnu": "unu", "yeah": "ye", "ova": "uova", "fren": "fren", "problem": "prablem",
    # A tuple means "take turns": each use gets the next spelling (the owner liked all of these).
    "screenshot": ("skriin-shot", "skriin pikcha"), "skriinshat": ("skriin-shot", "skriin pikcha"),
    "screenshots": ("skriin-shot dem", "skriin pikcha dem"),
    "remember": ("memba", "rimemba", "ri-mem-ba"), "rimemba": ("memba", "rimemba", "ri-mem-ba"),
}
_TURNS: dict = {}                     # word -> itertools.cycle over its spellings


def _respell(w: str) -> str:
    """A word in the model's spelling. "timer's" is looked up as "timer" (Patois drops the "is")."""
    if w not in RESPELL and w.endswith("'s") and w[:-2] in RESPELL:
        w = w[:-2]
    v = RESPELL.get(w, w)
    if isinstance(v, tuple):
        if w not in _TURNS:
            _TURNS[w] = itertools.cycle(v)
        v = next(_TURNS[w])
    return v


def _number_words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("" if n % 10 == 0 else " " + _ONES[n % 10])
    if n < 1000:
        rest = n % 100
        return _ONES[n // 100] + " onjred" + ("" if not rest else " an " + _number_words(rest))
    if n < 1_000_000:
        rest = n % 1000
        return _number_words(n // 1000) + " tousan" + ("" if not rest else " " + _number_words(rest))
    return " ".join(_ONES[int(d)] for d in str(n))        # long numbers: digit by digit


def to_mms_text(text: str) -> str:
    """A reply as the model's alphabet: lowercase a-z, space, ' and - only."""
    t = (text or "").lower().replace("’", "'").replace("%", " percent ").replace("&", " and ")
    t = re.sub(r"(\d+)\.(\d+)", lambda m: f"{m.group(1)} point {' '.join(m.group(2))}", t)
    t = re.sub(r"\d+", lambda m: " " + _number_words(int(m.group())) + " ", t)
    words = []
    for w in re.findall(r"[a-z'\-]+", t):
        w = w.strip("'-")
        if not w:
            continue
        w = _respell(w)
        words.append(w.replace("q", "k").replace("x", "ks"))
    return " ".join(words)


def encode(text: str) -> list[int]:
    """Character ids with a blank between and around every character (HF VitsTokenizer add_blank)."""
    ids = [BLANK]
    for ch in text:
        if ch in CHAR_IDS:
            ids += [CHAR_IDS[ch], BLANK]
    return ids


def model_dir():
    return paths.sub("models") / "jamaican"


def is_downloaded() -> bool:
    return all((model_dir() / f).exists() for f in MODEL_FILES)


def download():
    from huggingface_hub import hf_hub_download
    for f in MODEL_FILES:
        log.info("Jamaican voice: downloading %s", f)
        hf_hub_download(MODEL_REPO, f, local_dir=str(model_dir()))
    log.info("Jamaican voice: downloaded")


def _feed(inp, ids: np.ndarray) -> np.ndarray:
    """Build one ONNX input by name (the VITS export uses x, x_length, noise_scale, length_scale,
    noise_scale_w; Piper-style exports use input, input_lengths, scales)."""
    name = inp.name.lower()
    shape = inp.shape or []
    if name in ("x", "input", "text", "input_ids"):
        return ids[None, :].astype(np.int64)
    if "length" in name and "scale" not in name:
        return np.array([len(ids)], dtype=np.int64)
    if name == "scales":
        return np.array([NOISE_SCALE, LENGTH_SCALE, NOISE_W], dtype=np.float32)
    value = {"noise_scale": NOISE_SCALE, "length_scale": LENGTH_SCALE}.get(name, NOISE_W)
    return np.array(value if len(shape) == 0 else [value], dtype=np.float32)


def to_out_rate(wave: np.ndarray, out_rate: int) -> np.ndarray:
    """Float audio at 16 kHz -> int16 at out_rate (linear resampling; fine for speech)."""
    wave = np.asarray(wave, dtype=np.float32).reshape(-1)
    if not len(wave):
        return np.zeros(0, dtype=np.int16)
    n = int(round(len(wave) * out_rate / MODEL_RATE))
    x = np.interp(np.linspace(0, len(wave) - 1, n), np.arange(len(wave)), wave)
    peak = float(np.max(np.abs(x))) or 1.0
    x = x / max(peak, 1.0) * 0.95 if peak > 1.0 else x * 0.95
    return (np.clip(x, -1, 1) * 32767).astype(np.int16)


class JamaicanVoice:
    """Loads the model once (downloading it in the background the first time)."""

    RETRY_DOWNLOAD_S = 600            # after a failed download, try again at most every 10 minutes

    def __init__(self):
        self.session = None
        self.broken = False               # model file failed to load: normal voice for this session
        self._lock = threading.Lock()
        self._downloading = False
        self._next_download = 0.0

    def ready(self) -> bool:
        """True once the model can speak; otherwise starts the download (if due) and returns False.
        Cheap to call before every sentence: a failed download waits RETRY_DOWNLOAD_S before trying
        again, and a model file that won't load is not tried again until Jarvis restarts."""
        if self.session is not None:
            return True
        if self.broken:
            return False
        if not is_downloaded():
            self._start_download()
            return False
        with self._lock:
            if self.session is None and not self.broken:
                try:
                    import onnxruntime as ort
                    opts = ort.SessionOptions()
                    opts.log_severity_level = 3
                    self.session = ort.InferenceSession(str(model_dir() / "model.onnx"), opts,
                                                        providers=["CPUExecutionProvider"])
                    log.info("Jamaican voice loaded; inputs %s",
                             [(i.name, i.shape, i.type) for i in self.session.get_inputs()])
                except Exception:
                    self.broken = True
                    log.warning("Jamaican voice model in %s won't load; using the normal voice until "
                                "Jarvis restarts (delete that folder to download it again)",
                                model_dir(), exc_info=True)
        return self.session is not None

    def _start_download(self):
        with self._lock:
            if self._downloading or time.monotonic() < self._next_download:
                return
            self._downloading = True

        def run():
            try:
                download()
            except Exception:
                self._next_download = time.monotonic() + self.RETRY_DOWNLOAD_S
                log.warning("Jamaican voice download failed; normal voice for now, retry in %d min",
                            self.RETRY_DOWNLOAD_S // 60, exc_info=True)
            finally:
                self._downloading = False
        threading.Thread(target=run, name="jamaican-download", daemon=True).start()

    def synth(self, text: str, out_rate: int) -> np.ndarray:
        mms = to_mms_text(text)
        if not mms:
            return np.zeros(0, dtype=np.int16)
        ids = np.array(encode(mms), dtype=np.int64)
        feeds = {i.name: _feed(i, ids) for i in self.session.get_inputs()}
        wave = self.session.run(None, feeds)[0]
        return to_out_rate(wave, out_rate)
