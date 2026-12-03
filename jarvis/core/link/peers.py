"""Paired PCs and what each may do here: %APPDATA%/Jarvis/link/peers.json.

Holds public things only (device id, name, the peer's public certificate and its fingerprint, last
address, permissions). Never a private key. Changed only by the settings window and by a successful
pairing; nothing a peer sends and no voice tool can change it.
"""
import json
import logging
import threading
import time
from dataclasses import asdict, dataclass, field

from .. import paths

log = logging.getLogger(__name__)

# Permissions set on the RECEIVING PC, per peer. Presence and intercom default on (v1 design);
# jumpscares default off: the person on this PC has to turn them on for each PC.
PERMISSIONS = {
    "presence": "See that this PC is on (needed for anything)",
    "intercom": "Intercom: speak short messages from it here",
    "jumpscare": "Jumpscares: let it pop up pictures on my screen",
}
DEFAULT_PERMISSIONS = {"presence": True, "intercom": True, "jumpscare": False}
SCARE_SIZES = ("small", "medium", "fit")


def clean_call_name(text) -> str:
    """A short spoken name for a paired PC: letters, digits, spaces, ' and - only, max 30 characters."""
    if not isinstance(text, str):
        return ""
    keep = "".join(c for c in text if c.isalnum() or c in " '-")
    return " ".join(keep.split())[:30]      # receiver's "biggest size allowed" (and the sender's choice)


@dataclass
class Peer:
    device_id: str
    name: str
    fingerprint: str              # sha256 of its certificate (pinned)
    cert_pem: str                 # its public certificate (checks its signatures)
    address: str = ""
    port: int = 0
    paired_at: float = field(default_factory=time.time)
    last_seen: float = 0.0
    permissions: dict = field(default_factory=lambda: dict(DEFAULT_PERMISSIONS))
    scare_max_size: str = "medium"   # jumpscares from this PC: biggest size shown here
    scare_volume: int = 40           # jumpscares from this PC: sound volume limit here, 0-100 %
    call_name: str = ""              # what the user here says for that PC ("Carsen"); only on this PC

    def __post_init__(self):
        if self.scare_max_size not in SCARE_SIZES:
            self.scare_max_size = "medium"
        if type(self.scare_volume) is not int:
            self.scare_volume = 40
        self.scare_volume = max(0, min(100, self.scare_volume))
        self.call_name = clean_call_name(self.call_name)

    @property
    def label(self) -> str:
        """The name the user here knows that PC by."""
        return self.call_name or self.name

    def allows(self, perm: str) -> bool:
        return bool(self.permissions.get("presence")) and bool(self.permissions.get(perm))


def _path():
    return paths.sub("link") / "peers.json"


class PeerStore:
    def __init__(self, path=None):
        self._path = path
        self._lock = threading.RLock()
        self._peers: dict[str, Peer] = {}
        self.load()

    @property
    def path(self):
        return self._path or _path()

    def load(self) -> None:
        with self._lock:
            self._peers = {}
            p = self.path
            if not p.exists():
                return
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                for d in data.get("peers", []):
                    perms = {**DEFAULT_PERMISSIONS, **{k: bool(v) for k, v in (d.get("permissions") or {}).items()
                                                       if k in PERMISSIONS}}
                    peer = Peer(**{**{k: v for k, v in d.items() if k in Peer.__dataclass_fields__},
                                   "permissions": perms})
                    self._peers[peer.device_id] = peer
            except Exception:
                log.exception("peers.json is unreadable; no PCs are paired until it's fixed (file left as is)")
                self._peers = {}

    def save(self) -> None:
        with self._lock:
            p = self.path
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps({"peers": [asdict(x) for x in self._peers.values()]}, indent=2),
                           encoding="utf-8")
            tmp.replace(p)

    def all(self) -> list[Peer]:
        with self._lock:
            return sorted(self._peers.values(), key=lambda x: x.name.lower())

    def get(self, device_id: str) -> Peer | None:
        with self._lock:
            return self._peers.get(device_id)

    def add(self, peer: Peer) -> None:
        """Pairing again with the same PC replaces the old entry (new certificate), keeping permissions."""
        with self._lock:
            old = self._peers.get(peer.device_id)
            if old:
                peer.permissions = dict(old.permissions)
                peer.scare_max_size, peer.scare_volume = old.scare_max_size, old.scare_volume
                peer.call_name = old.call_name
            self._peers[peer.device_id] = peer
            self.save()

    def remove(self, device_id: str) -> bool:
        with self._lock:
            gone = self._peers.pop(device_id, None)
            if gone:
                self.save()
            return bool(gone)

    def set_permission(self, device_id: str, perm: str, on: bool) -> None:
        if perm not in PERMISSIONS:
            raise ValueError(perm)
        with self._lock:
            peer = self._peers.get(device_id)
            if peer:
                peer.permissions[perm] = bool(on)
                self.save()

    def set_scare_limits(self, device_id: str, max_size: str | None = None, volume: int | None = None) -> None:
        """Receiver's limits for jumpscares from one PC (settings window only)."""
        if max_size is not None and max_size not in SCARE_SIZES:
            raise ValueError(max_size)
        with self._lock:
            peer = self._peers.get(device_id)
            if peer:
                if max_size is not None:
                    peer.scare_max_size = max_size
                if volume is not None:
                    peer.scare_volume = max(0, min(100, int(volume)))
                self.save()

    def set_call_name(self, device_id: str, name: str) -> None:
        """What the user here says for that PC (settings window only)."""
        with self._lock:
            peer = self._peers.get(device_id)
            if peer:
                peer.call_name = clean_call_name(name)
                self.save()

    def update_seen(self, device_id: str, address: str = "", port: int = 0) -> None:
        """Remember when and where a paired PC was last reached (saved at most once a minute)."""
        with self._lock:
            peer = self._peers.get(device_id)
            if not peer:
                return
            moved = (address and address != peer.address) or (port and port != peer.port)
            if address:
                peer.address = address
            if port:
                peer.port = port
            stale = time.time() - peer.last_seen > 60
            peer.last_seen = time.time()
            if moved or stale:
                self.save()
