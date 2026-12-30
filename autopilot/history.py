"""Remembers past uploads so topics never repeat and a re-run cannot double-post."""
import json
import re
from datetime import datetime
from pathlib import Path

from . import config


def now() -> datetime:
    return datetime.now(config.TIMEZONE)


def slot_for(moment: datetime) -> str:
    return "morning" if moment.hour < 15 else "evening"


def load(path: Path = config.HISTORY_FILE) -> list[dict]:
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def can_upload(entries: list[dict], moment: datetime) -> tuple[bool, str]:
    today = moment.date().isoformat()
    todays = [e for e in entries if e["date"] == today and e["slot"] != "extra"]  # an approved extra takes no place
    if len(todays) >= config.MAX_UPLOADS_PER_DAY:
        return False, f"daily limit of {config.MAX_UPLOADS_PER_DAY} already reached"
    slot = slot_for(moment)
    if any(e["slot"] == slot for e in todays):
        return False, f"the {slot} Short is already uploaded"
    return True, slot


def next_format(entries: list[dict], strategy: dict | None = None) -> str:
    """Pick the format used least recently, leaning toward this week's winning formats
    while still using every format now and then so the channel never looks repetitive."""
    recent = [e["format"] for e in reversed(entries)]
    # Least recently used first; never-used formats first of all, in config order
    by_age = sorted(config.FORMATS, key=lambda f: recent.index(f) if f in recent else len(recent), reverse=True)
    strategy = strategy or {}
    favour = [f for f in by_age if f in strategy.get("favour_formats", [])]
    # A favoured format fills at most every other video, and never two of the last three
    if favour and not (recent and recent[0] in favour):
        for name in favour:
            if name not in recent[:2]:
                return name
    avoid = set(strategy.get("avoid_formats", []))
    for name in by_age:
        if not (name in avoid and name in recent[:10]):  # weak formats still appear about once in 10
            return name
    return by_age[0]


STOPWORDS = {
    "the", "and", "for", "with", "how", "why", "what", "from", "that", "this", "into", "your", "are", "was",
    "hai", "kya", "kaise", "kyun", "aur", "mein", "main", "par", "sakta", "sakti", "hota", "hoti", "jaata",
    "wala", "wali", "ek", "ka", "ki", "ke", "ko", "se", "bhi", "nahi", "kitna", "kitni", "poore", "poora",
}


def _words(text: str) -> set[str]:
    words = {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in STOPWORDS}
    return {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in words}


def similarity(a: str, b: str) -> float:
    left, right = _words(a), _words(b)
    if not left or not right:
        return 0.0
    return len(left & right) / min(len(left), len(right))


def repeat_problem(entries: list[dict], text: str, url: str = "") -> str:
    """Returns why this topic or title repeats an earlier Short, or "" when it is new."""
    for entry in entries:
        if url and url in (entry.get("news_url"), *entry.get("sources", [])):
            return f"this news story was already used for: {entry['topic']}"
        for old in (entry["topic"], entry.get("title", "")):
            if similarity(text, old) >= config.REPEAT_SIMILARITY:
                return f"too similar to an earlier Short: {old}"
    return ""


def public_times(entries: list[dict]) -> list[datetime]:
    """When our latest Shorts went public or will go public (written down since 26 Dec 2026)."""
    return [datetime.fromisoformat(entry["public"]) for entry in entries[-20:] if entry.get("public")]


def record(entries: list[dict], moment: datetime, short: dict, video_id: str,
           path: Path = config.HISTORY_FILE, public: datetime | None = None) -> None:
    entries.append({
        "date": moment.date().isoformat(),
        "slot": "extra" if short.get("approved") else slot_for(moment),
        "public": (public or moment).isoformat(timespec="minutes"),
        "topic": short["topic"],
        "format": short["format"],
        "title": short["title"],
        "video_id": video_id,
        "sources": short["sources"],
        "news_url": short.get("news_url", ""),
        "style": short.get("style", "facts"),
        **{key: short[key] for key in ("third", "approved") if short.get(key)},
    })
    save(entries, path)


def save(entries: list[dict], path: Path = config.HISTORY_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
