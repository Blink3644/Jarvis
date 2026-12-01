"""Cleaning outside text (calendar titles, task names, messages from other Jarvis PCs) before it is spoken
or shown: one plain line, no control characters, short. Such text is data and never goes to the AI."""


def safe_line(text, limit: int = 80, empty: str = "") -> str:
    t = "".join(ch if ch.isprintable() else " " for ch in str(text or ""))
    t = " ".join(t.split()).replace('"', "'")
    return (t[:limit - 3] + "...") if len(t) > limit else (t or empty)
