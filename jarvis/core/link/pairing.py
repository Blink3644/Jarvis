"""Pairing with a 6-digit code (pure helpers; the network part is in transport.py).

The flow the user sees ("click Link, type the code in the popup"):
  1. On PC B, the user clicks Link next to PC A. B makes a code, shows it, and sends A a `pair_request`
     (just "B wants to link"; it carries no secret and grants nothing).
  2. A pops up "B wants to link with this PC". The person at A types the code B shows.
  3. A connects back to B and runs the same SPAKE2 exchange as before, with B as the side that holds
     the code. Typing the code is how the person at A says yes.

A 6-digit code is far too short to use as a password directly: anyone recording the traffic could try
all million codes offline. So both sides run SPAKE2 (a password-authenticated key exchange, the same
`spake2` package magic-wormhole uses): an attacker gets one guess per live attempt and learns nothing by
watching. Over the shared key each side proves it saw the same two certificate fingerprints (key
confirmation), so a man in the middle with his own certificate is caught too.

The code dies after one success, 3 attempts, or 5 minutes (time to walk to the other room). Only one pairing at a time.
"""
import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass, field

CODE_SECONDS = 300
REQUEST_SECONDS = CODE_SECONDS
NOT_NOW_SECONDS = 60      # after "Not now", that PC can't pop the box up again for this long
MAX_TRIES = 3
_SPAKE_ID = b"jarvis-link-pair-v1"

# 64 short, distinct words for the check phrase (6 bits each, 4 words).
WORDS = ("apple", "badger", "banjo", "basket", "beacon", "bridge", "button", "cactus", "camel", "candle",
         "canyon", "carrot", "castle", "cello", "cobalt", "comet", "copper", "coral", "dolphin", "dragon",
         "falcon", "feather", "garden", "ginger", "glacier", "harbor", "hazel", "helmet", "island", "jacket",
         "jungle", "kettle", "ladder", "lantern", "lemon", "magnet", "maple", "meadow", "mirror", "monkey",
         "nectar", "noodle", "orange", "otter", "panda", "pepper", "pigeon", "planet", "pocket", "puzzle",
         "rabbit", "ribbon", "rocket", "saddle", "salmon", "silver", "summit", "tiger", "tomato", "tunnel",
         "velvet", "violin", "walnut", "zebra")
assert len(WORDS) == 64 and len(set(WORDS)) == 64


def new_code() -> str:
    return f"{secrets.randbelow(10 ** 6):06d}"


def clean_code(text: str) -> str:
    """'123 456' / '123-456' -> '123456'; '' if it isn't 6 digits."""
    t = str(text or "").replace(" ", "").replace("-", "")
    return t if len(t) == 6 and t.isascii() and t.isdigit() else ""


def check_phrase(fp_a: str, fp_b: str) -> str:
    """Four words both PCs show after pairing; the same on both sides (order of the two doesn't matter)."""
    h = hashlib.sha256("|".join(sorted((fp_a, fp_b))).encode()).digest()
    n = int.from_bytes(h[:3], "big")
    return " ".join(WORDS[(n >> (6 * i)) & 63] for i in (3, 2, 1, 0))


def spake(code: str):
    from spake2 import SPAKE2_Symmetric
    return SPAKE2_Symmetric(code.encode("ascii"), idSymmetric=_SPAKE_ID)


def confirm_mac(key: bytes, role: str, client_fp: str, server_fp: str, client_id: str, server_id: str) -> str:
    """Key confirmation. role is 'client' or 'server' so one side's proof can't be bounced back."""
    msg = "|".join(("jarvis-link-confirm-v1", role, client_fp, server_fp, client_id, server_id)).encode()
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


@dataclass
class HostPairing:
    """The PC that shows the code (the one where the user clicked Link)."""
    code: str = field(default_factory=new_code)
    expires: float = field(default_factory=lambda: time.monotonic() + CODE_SECONDS)
    tries_left: int = MAX_TRIES
    busy: bool = False
    state: str = "waiting"        # waiting | paired | failed | cancelled
    peer_name: str = ""
    phrase: str = ""
    target_id: str = ""           # only this PC may use the code ("" = any, e.g. an older test path)
    target_name: str = ""

    def seconds_left(self) -> int:
        return max(0, int(self.expires - time.monotonic()))

    def active(self) -> bool:
        if self.state == "waiting" and self.seconds_left() <= 0:
            self.state = "expired"
        return self.state == "waiting"

    def use_try(self) -> bool:
        """Every attempt counts, finished or not. False when none are left (the code is then dead)."""
        if not self.active() or self.tries_left <= 0:
            return False
        self.tries_left -= 1
        return True

    def attempt_failed(self) -> None:
        if self.tries_left <= 0 and self.state == "waiting":
            self.state = "failed"


@dataclass
class LinkRequest:
    """'<PC> wants to link with this PC': the popup on the PC that types the code."""
    device_id: str
    name: str
    host: str
    port: int
    expires: float = field(default_factory=lambda: time.monotonic() + REQUEST_SECONDS)

    def active(self) -> bool:
        return time.monotonic() < self.expires
