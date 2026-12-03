"""Saved jumpscares on THIS PC: %APPDATA%/Jarvis/scares/ (scares.json + a ready-to-send copy of each file).

Each scare has a name you can say ("Foxy"), a picture, an optional sound, a size, a see-through level and a
favourite star. Files are prepared once when saved (picture -> PNG, sound -> WAV, as jumpscare.py sends
them), so moving or deleting the originals doesn't break a saved scare, and sending is instant.
Changed only in the settings window; the voice tools only read it. Nothing here is sent anywhere except
the one scare you send.
"""
import json
import logging
import random
import re
import threading
import uuid
from dataclasses import asdict, dataclass

from jarvis.core import paths

from . import jumpscare as js

log = logging.getLogger(__name__)

MAX_SCARES = 100
NAME_MAX = 30


def clean_name(text) -> str:
    keep = "".join(c for c in str(text or "") if c.isalnum() or c in " '-_.!")
    return " ".join(keep.replace("_", " ").split())[:NAME_MAX]


def name_from_file(path) -> str:
    """'scary_foxy.png' -> 'scary foxy'."""
    stem = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", str(path).replace("\\", "/").rsplit("/", 1)[-1])
    name = clean_name(stem.replace("-", " ").replace(".", " ")) or "scare"
    return name[0].upper() + name[1:]


@dataclass
class Scare:
    id: str
    name: str
    size: str = "fit"
    see_through: int = 30
    favorite: bool = False
    has_sound: bool = False
    sound_name: str = ""             # original sound file name, shown in settings

    def meta(self) -> str:
        size = {"small": "Small", "medium": "Medium", "fit": "Fit to screen"}[self.size]
        sound = f"sound: {self.sound_name}" if self.has_sound else "no sound"
        return f"{size} · {self.see_through} % see-through · {sound}"


class ScareLibrary:
    def __init__(self, folder=None):
        self._folder = folder
        self._lock = threading.RLock()
        self._scares: dict[str, Scare] = {}
        self.load()

    @property
    def folder(self):
        return self._folder or paths.sub("scares")

    def _file(self, sid: str, ext: str):
        return self.folder / f"{sid}.{ext}"

    # ---- load / save
    def load(self) -> None:
        with self._lock:
            self._scares = {}
            p = self.folder / "scares.json"
            if not p.exists():
                return
            try:
                for d in json.loads(p.read_text(encoding="utf-8")).get("scares", []):
                    s = Scare(**{k: v for k, v in d.items() if k in Scare.__dataclass_fields__})
                    if (re.fullmatch(r"[0-9a-f]{32}", s.id) and s.size in js.SIZES
                            and self._file(s.id, "png").exists()):
                        s.name = clean_name(s.name) or "scare"
                        s.see_through = max(0, min(js.SEE_THROUGH_MAX, int(s.see_through)))
                        s.has_sound = bool(s.has_sound) and self._file(s.id, "wav").exists()
                        self._scares[s.id] = s
            except Exception:
                log.exception("scares.json is unreadable; no saved scares until it's fixed (file left as is)")
                self._scares = {}

    def _save(self) -> None:
        p = self.folder / "scares.json"
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps({"scares": [asdict(s) for s in self._scares.values()]}, indent=2),
                       encoding="utf-8")
        tmp.replace(p)

    # ---- read
    def all(self) -> list[Scare]:
        """Favourites first, then by name."""
        with self._lock:
            return sorted(self._scares.values(), key=lambda s: (not s.favorite, s.name.lower()))

    def get(self, sid: str) -> Scare | None:
        with self._lock:
            return self._scares.get(sid)

    def names(self) -> list[str]:
        return [s.name for s in self.all()]

    def find(self, name: str) -> Scare | None:
        """The saved scare the user means (fuzzy: speech-to-text may spell it a bit differently)."""
        want = clean_name(name).lower()
        if not want:
            return None
        from rapidfuzz import fuzz
        best, score = None, 0
        for s in self.all():
            n = s.name.lower()
            sc = 100 if n == want else fuzz.WRatio(want, n)
            if sc > score:
                best, score = s, sc
        return best if score >= 65 else None     # short names: "foxie" vs "Foxy" scores 67

    def pick_random(self, rng=random) -> Scare | None:
        """A random favourite; with no favourites, any saved scare."""
        scares = self.all()
        favs = [s for s in scares if s.favorite]
        pool = favs or scares
        return rng.choice(pool) if pool else None

    def files(self, sid: str) -> tuple[bytes, bytes | None]:
        """(PNG bytes, WAV bytes or None) ready to send."""
        s = self.get(sid)
        if not s:
            raise KeyError(sid)
        image = self._file(sid, "png").read_bytes()
        sound = self._file(sid, "wav").read_bytes() if s.has_sound else None
        return image, sound

    # ---- change (settings window only)
    def add(self, name, picture_path, sound_path=None, size="fit", see_through=30, favorite=False) -> Scare:
        """Prepare the files and save. Raises js.BadMedia with a plain sentence."""
        name = clean_name(name)
        if not name:
            raise js.BadMedia("Give the scare a name first (that's what you'll say).")
        with self._lock:
            if len(self._scares) >= MAX_SCARES:
                raise js.BadMedia(f"You have {MAX_SCARES} saved scares. Delete some first.")
            if any(s.name.lower() == name.lower() for s in self._scares.values()):
                raise js.BadMedia(f"You already have a scare called {name}. Pick another name.")
        image, sound = js.prepare_files(picture_path, sound_path)
        s = Scare(uuid.uuid4().hex, name, size if size in js.SIZES else "fit",
                  max(0, min(js.SEE_THROUGH_MAX, int(see_through))), bool(favorite), bool(sound),
                  name_from_file(sound_path) if sound else "")
        with self._lock:
            self.folder.mkdir(parents=True, exist_ok=True)
            self._file(s.id, "png").write_bytes(image)
            if sound:
                self._file(s.id, "wav").write_bytes(sound)
            self._scares[s.id] = s
            self._save()
        return s

    def update(self, sid: str, name=None, size=None, see_through=None, favorite=None,
               picture_path=None, sound_path=None, remove_sound=False) -> Scare:
        """Change a saved scare. A new picture/sound replaces the old one. Raises js.BadMedia."""
        with self._lock:
            s = self._scares.get(sid)
            if not s:
                raise js.BadMedia("That scare isn't saved any more.")
            if name is not None:
                name = clean_name(name)
                if not name:
                    raise js.BadMedia("Give the scare a name first (that's what you'll say).")
                if any(o.id != sid and o.name.lower() == name.lower() for o in self._scares.values()):
                    raise js.BadMedia(f"You already have a scare called {name}. Pick another name.")
        image = js.prepare_files(picture_path, None)[0] if picture_path else None
        sound = js.prepare_files(None, sound_path, need_picture=False)[1] if sound_path else None
        with self._lock:
            if image:
                self._file(sid, "png").write_bytes(image)
            if sound:
                self._file(sid, "wav").write_bytes(sound)
                s.has_sound, s.sound_name = True, name_from_file(sound_path)
            elif remove_sound:
                self._file(sid, "wav").unlink(missing_ok=True)
                s.has_sound, s.sound_name = False, ""
            if name is not None:
                s.name = name
            if size in js.SIZES:
                s.size = size
            if see_through is not None:
                s.see_through = max(0, min(js.SEE_THROUGH_MAX, int(see_through)))
            if favorite is not None:
                s.favorite = bool(favorite)
            self._save()
            return s

    def delete(self, sid: str) -> bool:
        with self._lock:
            s = self._scares.pop(sid, None)
            if not s:
                return False
            for ext in ("png", "wav"):
                self._file(sid, ext).unlink(missing_ok=True)
            self._save()
            return True


_library = None


def library() -> ScareLibrary:
    global _library
    if _library is None:
        _library = ScareLibrary()
    return _library
