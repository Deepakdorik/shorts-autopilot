"""Remembers past uploads so topics never repeat and a re-run cannot double-post."""
import json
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
    todays = [e for e in entries if e["date"] == today]
    if len(todays) >= config.MAX_UPLOADS_PER_DAY:
        return False, f"daily limit of {config.MAX_UPLOADS_PER_DAY} already reached"
    slot = slot_for(moment)
    if any(e["slot"] == slot for e in todays):
        return False, f"the {slot} Short is already uploaded"
    return True, slot


def next_format(entries: list[dict]) -> str:
    """Pick the format used least recently."""
    recent = [e["format"] for e in reversed(entries)]
    never_used = [f for f in config.FORMATS if f not in recent]
    if never_used:
        return never_used[0]
    return max(config.FORMATS, key=recent.index)


def record(entries: list[dict], moment: datetime, short: dict, video_id: str,
           path: Path = config.HISTORY_FILE) -> None:
    entries.append({
        "date": moment.date().isoformat(),
        "slot": slot_for(moment),
        "topic": short["topic"],
        "format": short["format"],
        "title": short["title"],
        "video_id": video_id,
        "sources": short["sources"],
    })
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
