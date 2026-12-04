"""Jarvis Link wire format: the fixed list of message types and their schemas (pure, no network).

Every message is small JSON:  {"v": 1, "id": "<uuid>", "type": "<type>", "sent": "<utc time>", "body": {...}}
Anything else (unknown type or field, wrong value type, too long, > 16 KB, bad JSON) is refused here,
before any code acts on it. There is deliberately no "run this text" type, and no type for
shutdown/restart (owner decision).
"""
import datetime as dt
import json
import uuid

VERSION = 1
MAX_BYTES = 16 * 1024
BULK_MAX = 5 * 1024 * 1024      # all parts of one bulk transfer together
CHUNK_CHARS = 12000             # base64 chars per bulk_chunk (9000 bytes), well under MAX_BYTES

# field -> (type, limit). For str the limit is the max length; for int it's the max value (min 0).
_ID = (str, 64)
_NAME = (str, 60)
SCHEMAS: dict[str, dict[str, tuple[type, int]]] = {
    # connection setup
    "hello": {"device_id": _ID, "name": _NAME, "nonce": (str, 64)},          # server -> client, first
    "auth": {"device_id": _ID, "sig": (str, 200)},                           # client proves its key
    # pairing (SPAKE2 with the 6-digit code; see pairing.py)
    "pair_request": {"device_id": _ID, "name": _NAME, "port": (int, 65535)},   # "I want to link" (no secret)
    "pair_start": {"device_id": _ID, "name": _NAME, "spake": (str, 200), "cert": (str, 4000),
                   "port": (int, 65535)},
    "pair_reply": {"spake": (str, 200)},
    "pair_confirm": {"mac": (str, 128)},
    "pair_done": {"mac": (str, 128)},
    # v1 features
    "ping": {},                                                              # L1 presence
    "pong": {"name": _NAME},
    "intercom": {"text": (str, 300)},                                        # L2 intercom (cut to 120 on arrival)
    # bulk transfer: a file sent in pieces on one connection (see transport.py); limits checked before data
    "bulk_begin": {"for_type": (str, 32), "part": (str, 16), "bytes": (int, BULK_MAX), "sha256": (str, 64)},
    "bulk_chunk": {"data": (str, CHUNK_CHARS)},                              # base64
    "jumpscare": {"size": (str, 8), "see_through": (int, 80)},              # sent after its bulk parts
    # replies
    "ok": {},
    "error": {"code": (str, 32), "message": (str, 200)},
}

# error codes a peer may send back
ERRORS = ("bad_message", "version", "not_paired", "not_allowed", "no_pairing", "busy", "wrong_code",
          "muted", "rate_limited", "unknown_type", "failed", "not_now")


class BadMessage(ValueError):
    """The message was refused (the reason is for the log, never shown to the AI)."""


class VersionMismatch(BadMessage):
    def __init__(self, their_version):
        super().__init__(f"protocol version {their_version!r}")
        self.their_version = their_version


def make(type_: str, **body) -> str:
    """Build a message. Checks it against the schema too, so we never send something we'd refuse."""
    msg = {"v": VERSION, "id": uuid.uuid4().hex, "type": type_,
           "sent": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "body": body}
    raw = json.dumps(msg, separators=(",", ":"))
    parse(raw)
    return raw


def parse(raw) -> tuple[str, dict]:
    """(type, body) of a valid message, else BadMessage."""
    if isinstance(raw, (bytes, bytearray)):
        if len(raw) > MAX_BYTES:
            raise BadMessage("too big")
        try:
            raw = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise BadMessage("not UTF-8") from None
    if not isinstance(raw, str):
        raise BadMessage("not text")
    if len(raw.encode("utf-8")) > MAX_BYTES:
        raise BadMessage("too big")
    try:
        msg = json.loads(raw)
    except ValueError:
        raise BadMessage("bad JSON") from None
    if not isinstance(msg, dict):
        raise BadMessage("not an object")
    if "v" in msg and msg["v"] != VERSION:
        raise VersionMismatch(msg["v"])
    if set(msg) != {"v", "id", "type", "sent", "body"}:
        raise BadMessage("wrong envelope fields")
    if not (isinstance(msg["id"], str) and 0 < len(msg["id"]) <= 64):
        raise BadMessage("bad id")
    if not (isinstance(msg["sent"], str) and len(msg["sent"]) <= 40):
        raise BadMessage("bad time")
    t = msg["type"]
    if not isinstance(t, str) or t not in SCHEMAS:
        raise BadMessage("unknown type")
    body = msg["body"]
    if not isinstance(body, dict):
        raise BadMessage("body is not an object")
    schema = SCHEMAS[t]
    if set(body) != set(schema):
        raise BadMessage(f"{t}: wrong fields")
    for k, (kind, limit) in schema.items():
        v = body[k]
        if kind is int:
            if type(v) is not int or not 0 <= v <= limit:
                raise BadMessage(f"{t}.{k}: bad number")
        elif not isinstance(v, kind) or len(v) > limit:
            raise BadMessage(f"{t}.{k}: bad value")
    return t, body
