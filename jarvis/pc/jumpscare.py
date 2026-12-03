"""Jumpscares on a linked PC (a prank, owner-approved 2026-12-02).

Settings > Linked PCs has a "Send a jumpscare" card: a picture (and an optional short sound) pops up on a
paired PC, partly see-through, clicks pass through it, Esc closes it, and it fades out by itself.

Safety ("nothing malicious can come through"):
- Only paired PCs, and only when the receiving PC turned "Jumpscares" on for that PC (off by default).
  That, the cooldown and mute are checked by the link BEFORE any data is accepted.
- The sender re-encodes everything: picture -> PNG (<= 1600 px, <= 4 MB), sound -> plain 16-bit mono WAV.
- The receiver only accepts exactly that: PNG checked before its pixels are decoded (no decompression
  bombs, one frame only), WAV read with Python's own `wave` module (no audio codec on this side).
- Nothing received is saved to disk, sent to the AI, or logged (only "jumpscare from <PC>").
- The receiver's own limits win: biggest size and sound volume, set per PC in its settings window.
By voice you can only SEND a saved scare ("jumpscare Carsen with Foxy") or list them; saving scares,
permissions and limits are settings-window only.
"""
import io
import logging
import re
import threading
import time
import warnings
import wave

import numpy as np

from jarvis.core.registry import Tool
from jarvis.core.safe_text import safe_line

log = logging.getLogger(__name__)

SIZES = ("small", "medium", "fit")
MAX_SIDE = 1600
IMAGE_MAX_BYTES = 4 * 1024 * 1024
SOUND_RATE = 24000                 # the speaker output rate, so the receiver never resamples
SOUND_MAX_S = 5
SOUND_MAX_BYTES = 400 * 1024
SEE_THROUGH_MAX = 80
COOLDOWN_S = 30
_PNG_SIG = b"\x89PNG\r\n\x1a\n"


class BadMedia(ValueError):
    """A picture or sound was refused (reason for the log only)."""


# ---------- sender: prepare files ----------
def prepare_image(path) -> bytes:
    """Any picture Pillow can open -> PNG bytes (RGBA, transparency kept, <= 1600 px, <= 4 MB)."""
    from PIL import Image, ImageOps
    with Image.open(path) as im:
        im.seek(0)                                        # first frame of a GIF/animated picture
        im = ImageOps.exif_transpose(im)
        im = im.convert("RGBA")
    scale = min(1.0, MAX_SIDE / max(im.size))
    while True:
        w, h = max(1, round(im.width * scale)), max(1, round(im.height * scale))
        out = im if (w, h) == im.size else im.resize((w, h), Image.LANCZOS)
        buf = io.BytesIO()
        out.save(buf, "PNG", optimize=True)
        if buf.tell() <= IMAGE_MAX_BYTES:
            return buf.getvalue()
        scale *= 0.8


def prepare_sound(path) -> bytes:
    """Any sound miniaudio reads (mp3, wav, ogg, flac) -> mono 16-bit 24 kHz WAV, cut to 5 s."""
    import miniaudio
    d = miniaudio.decode_file(str(path), output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1,
                              sample_rate=SOUND_RATE)
    pcm = np.frombuffer(d.samples, dtype=np.int16)[:SOUND_RATE * SOUND_MAX_S]
    if not len(pcm):
        raise BadMedia("empty sound")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SOUND_RATE)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


# ---------- receiver: check files ----------
def read_image(data: bytes):
    """PNG bytes from another PC -> RGBA picture, or BadMedia. Size is checked before decoding pixels."""
    from PIL import Image
    if not isinstance(data, (bytes, bytearray)) or len(data) > IMAGE_MAX_BYTES or not data.startswith(_PNG_SIG):
        raise BadMedia("not a PNG")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            im = Image.open(io.BytesIO(data), formats=["PNG"])
            w, h = im.size
            if not (0 < w <= MAX_SIDE and 0 < h <= MAX_SIDE):
                raise BadMedia("picture too big")
            if getattr(im, "n_frames", 1) != 1:
                raise BadMedia("animated picture")
            im.load()
            return im.convert("RGBA")
    except BadMedia:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning, OSError, SyntaxError, ValueError,
            EOFError, MemoryError) as e:
        raise BadMedia(f"picture refused ({type(e).__name__})") from None


def read_sound(data: bytes) -> np.ndarray:
    """WAV bytes from another PC -> int16 samples at 24 kHz, or BadMedia."""
    if not isinstance(data, (bytes, bytearray)) or len(data) > SOUND_MAX_BYTES:
        raise BadMedia("sound too big")
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getcomptype()) != (1, 2, SOUND_RATE, "NONE"):
                raise BadMedia("wrong sound format")
            n = w.getnframes()
            if not 0 < n <= SOUND_RATE * SOUND_MAX_S:
                raise BadMedia("sound too long")
            raw = w.readframes(n)
    except BadMedia:
        raise
    except (wave.Error, EOFError, ValueError, OSError) as e:
        raise BadMedia(f"sound refused ({type(e).__name__})") from None
    if len(raw) != n * 2:
        raise BadMedia("sound cut short")
    return np.frombuffer(raw, dtype="<i2").astype(np.int16)


def effective_size(sent: str, cap: str) -> str:
    """The smaller of what the sender chose and what this PC allows."""
    sent = sent if sent in SIZES else "medium"
    cap = cap if cap in SIZES else "medium"
    return SIZES[min(SIZES.index(sent), SIZES.index(cap))]


def limit_volume(pcm: np.ndarray, volume: int) -> np.ndarray:
    """Scale samples to the receiver's volume limit (0-100 %)."""
    v = max(0, min(100, int(volume)))
    return np.clip(pcm.astype(np.int32) * v // 100, -32768, 32767).astype(np.int16)


# ---------- receiving ----------
def make_handler(registry, clock=time.monotonic):
    """(ready, handle) for link.on(). ready runs before any data is accepted."""
    state = {"last": -1e9}
    lock = threading.Lock()

    def ready(peer):
        if registry.is_muted():
            return "muted"
        if clock() - state["last"] < COOLDOWN_S:
            return "busy"
        return None

    def handle(peer, body, blobs):
        with lock:
            if ready(peer):
                return "error", {"code": "busy", "message": ""}
            try:
                img = read_image(blobs.get("image"))
            except BadMedia as e:
                log.info("jumpscare from %s refused: %s", peer.name, e)
                return "error", {"code": "bad_message", "message": ""}
            pcm = None
            if blobs.get("sound"):
                try:
                    pcm = read_sound(blobs["sound"])
                except BadMedia as e:
                    log.info("jumpscare sound from %s refused (picture still shown): %s", peer.name, e)
            state["last"] = clock()
        size = effective_size(body.get("size"), peer.scare_max_size)
        see_through = max(0, min(SEE_THROUGH_MAX, int(body.get("see_through", 30))))
        log.info("jumpscare from %s", peer.name)
        registry.ui_event("jumpscare", {"image": img, "size": size, "see_through": see_through})
        if pcm is not None and peer.scare_volume > 0:
            registry.play_sound(limit_volume(pcm, peer.scare_volume))
        return "ok", {}
    return ready, handle


# ---------- sending (settings window and voice) ----------
def prepare_files(image_path, sound_path, need_picture=True):
    """(PNG bytes or None, WAV bytes or None) from files on this PC. Raises BadMedia with a plain sentence."""
    image = sound = None
    if image_path:
        try:
            image = prepare_image(image_path)
        except Exception:
            log.info("jumpscare: picture unreadable", exc_info=True)
            raise BadMedia("I couldn't open that picture. Try a PNG or JPG.") from None
    elif need_picture:
        raise BadMedia("Choose a picture first.")
    if sound_path:
        try:
            sound = prepare_sound(sound_path)
        except Exception:
            log.info("jumpscare: sound unreadable", exc_info=True)
            raise BadMedia("I couldn't open that sound. Try an MP3 or WAV.") from None
    return image, sound


def _clean_body(size, see_through) -> dict:
    return {"size": size if size in SIZES else "medium",
            "see_through": max(0, min(SEE_THROUGH_MAX, int(see_through)))}


def send_files(device_id: str, image: bytes, sound: bytes | None, size: str, see_through: int,
               what: str = "") -> tuple[bool, str]:
    """Send prepared files. (sent?, plain sentence); never raises."""
    from jarvis.core.link import LinkError, link
    peer = link.store.get(device_id)
    if not peer:
        return False, "Pick a paired PC to send it to."
    parts = {"image": image, **({"sound": sound} if sound else {})}
    try:
        link.send_bulk(device_id, "jumpscare", _clean_body(size, see_through), parts)
    except LinkError as e:
        return False, str(e)
    except Exception:
        log.exception("jumpscare send failed")
        return False, f"Sending to {peer.label} failed. Details are in the log."
    return True, f"Sent {what + ' ' if what else ''}to {peer.label}."


def send_jumpscare(device_id: str, image_path, sound_path, size: str, see_through: int) -> str:
    """Send one scare made from files. Returns a plain sentence for the settings card; never raises."""
    try:
        image, sound = prepare_files(image_path, sound_path)
    except BadMedia as e:
        return str(e)
    return send_files(device_id, image, sound, size, see_through)[1]


def send_saved(device_id: str, scare_id: str) -> str:
    from .scare_library import library
    s = library().get(scare_id)
    if not s:
        return "That scare isn't saved any more."
    try:
        image, sound = library().files(scare_id)
    except OSError:
        log.exception("saved scare files missing")
        return f"The files for {s.name} are missing. Delete it and add it again."
    return send_files(device_id, image, sound, s.size, s.see_through, what=s.name)[1]


def _show_here(registry, image: bytes, sound: bytes | None, size: str, see_through: int) -> str:
    try:
        img, pcm = read_image(image), (read_sound(sound) if sound else None)
    except BadMedia:
        return "That picture couldn't be shown."
    registry.ui_event("jumpscare", {"image": img, **_clean_body(size, see_through)})
    if pcm is not None:
        registry.play_sound(limit_volume(pcm, 40))
    return "Showing it here. Press Esc to close it."


def make_preview(registry):
    def preview(image_path, sound_path, size: str, see_through: int) -> str:
        """Show it on this PC exactly as it's sent (receiver limits aside)."""
        try:
            image, sound = prepare_files(image_path, sound_path)
        except BadMedia as e:
            return str(e)
        return _show_here(registry, image, sound, size, see_through)
    return preview


def make_preview_saved(registry):
    def preview_saved(scare_id: str) -> str:
        from .scare_library import library
        s = library().get(scare_id)
        if not s:
            return "That scare isn't saved any more."
        image, sound = library().files(scare_id)
        return _show_here(registry, image, sound, s.size, s.see_through)
    return preview_saved


# ---------- voice ----------
def _wants_random(scare: str) -> bool:
    """'', 'random', 'a random favourite', 'any of my favourites', 'surprise me' -> True."""
    t = " ".join(str(scare or "").lower().split())
    return not t or bool(re.search(r"\b(?:random|surprise|any|whatever|favou?rites?)\b", t))


def jumpscare_pc(pc: str = "", scare: str = "") -> dict:
    """Voice: send a saved scare (or a random favourite) to a linked PC."""
    from jarvis.core.link import link
    from . import link_tools
    from .scare_library import library
    lib = library()
    if not lib.all():
        return {"error": "You have no saved scares yet. Add some in Settings > Linked PCs > Saved scares."}
    peers = link.store.all() if link.running else []
    p = link_tools.find_peer(pc, peers)
    if not p:
        names = ", ".join(x.label for x in peers)
        return {"error": f"Which PC? Linked: {names}." if names else "No other PCs are linked yet."}
    s = lib.find(scare) if scare and lib.find(scare) else (lib.pick_random() if _wants_random(scare) else None)
    if not s:
        return {"error": f"I don't have a scare called {safe_line(scare, 30)}. Saved: {', '.join(lib.names())}."}
    sent, msg = send_files(p.device_id, *lib.files(s.id), s.size, s.see_through, what=s.name)
    return {"ok": True, "message": msg} if sent else {"error": msg}


def list_scares() -> dict:
    from .scare_library import library
    scares = library().all()
    if not scares:
        return {"scares": [], "note": "None saved yet (Settings > Linked PCs > Saved scares)."}
    return {"scares": [s.name + (" (favourite)" if s.favorite else "") for s in scares]}


def _confirm_text(args) -> str:
    return f"send the {safe_line(args.get('scare') or 'random', 30)} jumpscare to {safe_line(args.get('pc'), 30) or 'that PC'}"


def _voice_available() -> bool:
    from jarvis.core.link import link
    from .scare_library import library
    return bool(link.listening and link.store.all() and library().all())


def _hint_words() -> list[str]:
    from jarvis.core.link import link
    from .scare_library import library
    return library().names() + [p.call_name for p in link.store.all() if p.call_name]


def topic_match(text: str) -> bool:
    return bool(re.search(r"\b(?:jump ?scare|scare|scares|spook|prank)\b", (text or "").lower()))


def register(registry, cfg) -> None:
    from jarvis.core.link import link
    from .scare_library import library
    ready, handle = make_handler(registry)
    link.on("jumpscare", "jumpscare", handle, parts={"image": IMAGE_MAX_BYTES, "sound": SOUND_MAX_BYTES},
            ready=ready)
    link.extras["jumpscare_send"] = send_jumpscare
    link.extras["jumpscare_preview"] = make_preview(registry)
    link.extras["jumpscare_send_saved"] = send_saved
    link.extras["jumpscare_preview_saved"] = make_preview_saved(registry)
    link.extras["scare_library"] = library
    link.extras["hint_words"] = lambda: registry.add_hint_words(_hint_words())
    try:
        registry.add_hint_words(_hint_words())
    except Exception:
        log.debug("scare hint words unavailable", exc_info=True)
    registry.register(Tool(
        name="jumpscare_pc",
        description="Prank: pop one of the user's saved jumpscare pictures up on another of their linked Jarvis "
                    "PCs, e.g. 'jumpscare Carsen with Foxy' or 'scare Carsen with a random favourite'. "
                    "pc: the PC's name as the user said it. scare: the saved scare's name, or 'random' (a random "
                    "favourite; also when the user names none). Only when the user asks to send one.",
        handler=jumpscare_pc, module="pc", visual=False, available=_voice_available, confirm_text=_confirm_text,
        parameters={"type": "object", "properties": {"pc": {"type": "string"}, "scare": {"type": "string"}},
                    "required": ["pc"]}))
    registry.register(Tool(
        name="list_scares",
        description="List the user's saved jumpscares by name (favourites marked).",
        handler=list_scares, module="pc", visual=False, side_effect=False, available=_voice_available,
        parameters={"type": "object", "properties": {}}))


TOPICS = [("jumpscare", topic_match, ["jumpscare_pc", "list_scares"])]
