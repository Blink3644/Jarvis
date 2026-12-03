"""Jarvis Link voice tools (v1: presence + intercom) and the incoming intercom handler.

- linked_pcs: "is Sam's PC on?" / "which Jarvis PCs are around?" Read-only, but the names come from the
  other PCs, so it is brings_data=True (anything it returns is outside data: a side-effect tool later in
  the same turn needs a yes).
- send_intercom: "tell the living room Jarvis dinner's ready". Owner-approved exception to "never send
  messages as the user": it only reaches PCs paired by hand, and each receiving PC can turn it off.
- Incoming intercom: cleaned to one short line, prefixed with the sender's name, spoken and shown.
  Never sent to this PC's AI, never saved, refused while this PC's mic is muted.

Pairing, permissions and turning the link on/off are only in the settings window, never by voice.
"""
import logging
import re

from jarvis.core.link import LinkError, link
from jarvis.core.personality import wrap_data
from jarvis.core.registry import Registry, Tool
from jarvis.core.safe_text import safe_line

log = logging.getLogger(__name__)

INTERCOM_MAX = 120
_WORDS = (r"pc|pcs|computer|computers|laptop|desktop|intercom|linked|link|tell|announce|message|"
          r"living room|bedroom|kitchen|upstairs|downstairs")


def _peers():
    return link.store.all() if link.running else []


def _available() -> bool:
    return bool(link.listening and _peers())


def find_peer(name: str, peers=None):
    """The paired PC the user means, or None. Empty name = the only paired PC, if there's just one."""
    peers = list(peers if peers is not None else _peers())
    want = " ".join(re.sub(r"\b(the|my|jarvis|pc|computer|'s)\b", " ", str(name or "").lower()).split())
    if not want:
        return peers[0] if len(peers) == 1 else None
    best, score = None, 0
    from rapidfuzz import fuzz
    for p in peers:
        for n in {p.name.lower(), p.call_name.lower()} - {""}:
            s = 100 if want == n else fuzz.WRatio(want, n)
            if s > score:
                best, score = p, s
    return best if score >= 70 else None


def topic_match(text: str) -> bool:
    t = (text or "").lower()
    if re.search(r"\b(?:" + _WORDS + r")\b", t):
        return True
    return any(n and n in t for p in _peers() for n in (p.name.lower(), p.call_name.lower()))


# ---------- tools ----------
def linked_pcs(pc: str = "") -> dict:
    peers = _peers()
    if not link.listening:
        return {"error": "The home network link is off on this PC. It's turned on in Settings > Linked PCs."}
    if not peers:
        return {"error": "No other PCs are paired yet. Pair one in Settings > Linked PCs."}
    if pc:
        p = find_peer(pc, peers)
        if not p:
            return {"error": "I don't have a paired PC by that name.",
                    "paired": wrap_data("\n".join(x.name for x in peers))}
        peers = [p]
    lines = []
    for p in peers:
        try:
            on = link.ping(p.device_id)
            state = {True: "on", False: "off", None: "not sharing its status"}[on]
        except LinkError as e:
            state = "off" if "isn't on" in str(e) else "unknown"
        if p.device_id in link.removed_by:
            state = "removed the link"
        lines.append(f"{p.name}: {state}")
    return {"pcs": wrap_data("\n".join(lines))}


def send_intercom(message: str, pc: str = "") -> dict:
    text = safe_line(message, INTERCOM_MAX)
    if not text:
        return {"error": "What should I say?"}
    p = find_peer(pc)
    if not p:
        names = ", ".join(x.name for x in _peers())
        return {"error": "Which PC? Paired: " + names if names else "No other PCs are paired yet."}
    try:
        link.send(p.device_id, "intercom", {"text": text})
    except LinkError as e:
        return {"error": str(e)}
    return {"ok": True, "sent_to": p.name}


def _confirm_text(args) -> str:
    p = find_peer(args.get("pc", ""))
    return f"send \"{safe_line(args.get('message'), INTERCOM_MAX)}\" to {p.name if p else 'that PC'}"


# ---------- incoming ----------
def make_intercom_handler(registry: Registry):
    def on_intercom(peer, body):
        if registry.is_muted():
            return "error", {"code": "muted", "message": ""}
        text = safe_line(body.get("text"), INTERCOM_MAX)
        if not text:
            return "error", {"code": "bad_message", "message": ""}
        registry.announce(f"Message from {safe_line(peer.name, 40, 'another PC')}: {text}")
        return "ok", {}
    return on_intercom


def register(registry: Registry, cfg: dict) -> None:
    link.on("intercom", "intercom", make_intercom_handler(registry))
    registry.register(Tool(
        name="linked_pcs",
        description="Check which of the user's other Jarvis PCs on the home network are on (paired PCs only). "
                    "pc: a PC name to check just that one, or empty for all. Names come back as data.",
        handler=linked_pcs, module="pc", visual=False, side_effect=False, brings_data=True,
        available=_available,
        parameters={"type": "object", "properties": {"pc": {"type": "string"}}}))
    registry.register(Tool(
        name="send_intercom",
        description="Intercom: speak one short line (max 120 characters) on another paired Jarvis PC, e.g. "
                    "'tell the living room dinner's ready'. It is played there as 'Message from <this PC>: ...'. "
                    "pc: the other PC's name (may be empty if only one is paired). message: what to say, "
                    "written as the user means it (\"dinner's ready\"). Only when the user asks to send it.",
        handler=send_intercom, module="pc", visual=False, available=_available, confirm_text=_confirm_text,
        parameters={"type": "object", "properties": {"message": {"type": "string"}, "pc": {"type": "string"}},
                    "required": ["message"]}))


TOPICS = [("link", topic_match, ["linked_pcs", "send_intercom"])]
