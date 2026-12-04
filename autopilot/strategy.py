"""Every 7 days: reads how each Short performed, works out why, and sets the next week's strategy.

The strategy only steers topic choice, hooks, titles and which formats appear more often.
It can never switch off a safety rule, the fact-check or format variety."""
import json
from datetime import date, datetime
from pathlib import Path

from . import config, history

SLOT_TIMES = {"morning": (9, 17), "evening": (19, 17)}


def load(path: Path = config.STRATEGY_FILE) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def is_due(strategy: dict, today: date, entries: list[dict]) -> bool:
    if not entries:
        return False
    since = strategy.get("updated") or entries[0]["date"]
    return (today - date.fromisoformat(since)).days >= config.STRATEGY_DAYS


def uploaded_at(entry: dict) -> datetime:
    hour, minute = SLOT_TIMES.get(entry.get("slot"), (12, 0))
    return datetime.fromisoformat(entry["date"]).replace(hour=hour, minute=minute, tzinfo=config.TIMEZONE)


def fetch_stats(youtube, entries: list[dict], moment: datetime) -> None:
    """Adds current views, likes and comments to each entry that has a video."""
    ids = [e["video_id"] for e in entries if e.get("video_id")]
    found = {}
    for start in range(0, len(ids), 50):
        response = youtube.videos().list(part="statistics", id=",".join(ids[start:start + 50])).execute()
        for item in response.get("items", []):
            stats = item.get("statistics", {})
            found[item["id"]] = {
                "views": int(stats.get("viewCount", 0)),
                "likes": int(stats.get("likeCount", 0)),
                "comments": int(stats.get("commentCount", 0)),
                "checked": moment.isoformat(timespec="minutes"),
            }
    for entry in entries:
        if entry.get("video_id") in found:
            entry["stats"] = found[entry["video_id"]]


def _rows(entries: list[dict], moment: datetime) -> list[dict]:
    rows = []
    for entry in entries:
        if "stats" not in entry:
            continue
        hours = (moment - uploaded_at(entry)).total_seconds() / 3600
        if hours < config.MIN_REVIEW_AGE_HOURS:
            continue
        stats = entry["stats"]
        rows.append({
            "date": entry["date"], "format": entry["format"], "title": entry["title"], "topic": entry["topic"],
            "views": stats["views"], "likes": stats["likes"], "comments": stats["comments"],
            "days_live": round(hours / 24, 1),
        })
    return rows


def _format_summary(rows: list[dict]) -> dict:
    summary = {}
    for name in config.FORMATS:
        views = [r["views"] for r in rows if r["format"] == name]
        if views:
            summary[name] = {"videos": len(views), "average_views": round(sum(views) / len(views))}
    return summary


REVIEW_SCHEMA = {
    "type": "object",
    "required": ["diagnosis", "plan", "favour_formats", "avoid_formats"],
    "properties": {
        "diagnosis": {"type": "array", "items": {"type": "string"}},
        "plan": {"type": "string"},
        "favour_formats": {"type": "array", "items": {"type": "string", "enum": list(config.FORMATS)}},
        "avoid_formats": {"type": "array", "items": {"type": "string", "enum": list(config.FORMATS)}},
    },
}


def _ask_for_review(session, rows: list[dict], summary: dict, previous: dict) -> dict:
    from . import brain

    best = sorted(rows, key=lambda r: r["views"], reverse=True)
    table = "\n".join(
        f"- {r['date']} | {r['format']} | {r['views']} views, {r['likes']} likes, {r['comments']} comments, "
        f"{r['days_live']} days live | {r['title']}" for r in best
    )
    old_plan = previous.get("plan", "(no earlier strategy: this is the first review)")
    return brain.ask(session, f"""You are reviewing the last weeks of our YouTube Shorts channel to find what gets views.

Every Short we published, best first:
<videos>
{table}
</videos>

Average views per format:
<formats>
{json.dumps(summary, ensure_ascii=False)}
</formats>

Last week's strategy, which these numbers partly reflect:
<previous_strategy>
{old_plan}
</previous_strategy>

1. diagnosis: 3 to 5 short points explaining, from these numbers only, what the best Shorts have in common
   (topic area, hook, title wording, format) and what the weakest ones did wrong. Say plainly if there is too little
   data to be sure. Do not invent numbers.
2. plan: the strategy for the next 7 days in at most 150 words: which topic areas to lean into, how to open the hook,
   which title patterns to copy, and ONE new thing to test this week so next week's review can measure it.
   Keep everything honest: no clickbait, no misleading titles, no asking for likes, no copying other channels,
   no repeating topics. Variety of formats must stay.
3. favour_formats: 1 or 2 formats that did best. avoid_formats: 0 to 2 formats that clearly did worst
   (they will still appear now and then). Leave both empty if the data cannot tell.""", REVIEW_SCHEMA)


def _report(moment: datetime, rows: list[dict], summary: dict, review: dict) -> str:
    rows = sorted(rows, key=lambda r: r["views"], reverse=True)
    lines = [
        f"# Weekly review: {moment.date().isoformat()}",
        "",
        "Made automatically from YouTube view counts. The plan below steers the next 7 days of Shorts.",
        "",
        "## Why some Shorts did better",
        "",
        *[f"- {point}" for point in review["diagnosis"]],
        "",
        "## Plan for the next 7 days",
        "",
        review["plan"],
        "",
        f"Shown more often: {', '.join(review['favour_formats']) or 'no change'}. "
        f"Shown less often: {', '.join(review['avoid_formats']) or 'none'}.",
        "",
        "## Formats",
        "",
        "| Format | Shorts | Average views |",
        "|---|---|---|",
        *[f"| {name} | {s['videos']} | {s['average_views']} |" for name, s in summary.items()],
        "",
        "## Every Short, best first",
        "",
        "| Date | Views | Likes | Comments | Format | Title |",
        "|---|---|---|---|---|---|",
        *[f"| {r['date']} | {r['views']} | {r['likes']} | {r['comments']} | {r['format']} | "
          f"{r['title'].replace('|', '/')} |" for r in rows],
        "",
    ]
    return "\n".join(lines)


def pick_winners(rows: list[dict]) -> list[dict]:
    """Recent Shorts that clearly beat the channel's usual views. The next few videos take on similar everyday
    questions (never the same topic), until the hit is more than FOLLOW_DAYS old."""
    if len(rows) < config.MIN_REVIEW_VIDEOS:
        return []
    views = sorted(r["views"] for r in rows)
    median = views[len(views) // 2]
    bar = max(config.FOLLOW_MIN_VIEWS, config.FOLLOW_FACTOR * max(1, median))
    hits = [r for r in rows if r["views"] >= bar and r["days_live"] <= config.FOLLOW_DAYS]
    hits.sort(key=lambda r: r["views"], reverse=True)
    return [{"title": r["title"], "topic": r["topic"], "views": r["views"]} for r in hits[:3]]


def plan_text(strategy: dict) -> str:
    """The plan the writer follows, plus our recent hits to build on."""
    plan = strategy.get("plan", "")
    winners = strategy.get("winners") or []
    if not winners:
        return plan
    hits = "\n".join(f"- {w['title']} ({w['views']} views): {w['topic']}" for w in winners)
    return f"""{plan}

Our recent hits, far above our usual views:
{hits}
Double down on what made them work: choose a NEW everyday question of the same kind (something viewers see or
use at home every day, asked the same curious way), with a title in the same pattern. Never repeat, reword or
continue their topics.""".strip()


def review_if_due(session, youtube, entries: list[dict], moment: datetime) -> dict:
    """Returns the strategy to use now. Never stops an upload: on any problem it keeps the old strategy."""
    strategy = load()
    if not is_due(strategy, moment.date(), entries):
        return strategy
    try:
        fetch_stats(youtube, entries, moment)
        history.save(entries)
        rows = _rows(entries, moment)
        if len(rows) < config.MIN_REVIEW_VIDEOS:
            print(f"Weekly review waits: only {len(rows)} Shorts are at least 2 days old")
            return strategy
        winners = pick_winners(rows)
        if winners:
            print("Recent hits to build on: " + "; ".join(f"{w['title']} ({w['views']})" for w in winners))
        strategy = {**strategy, "winners": winners}  # kept even if the AI review below fails
        summary = _format_summary(rows)
        review = _ask_for_review(session, rows, summary, strategy)
        strategy = {"updated": moment.date().isoformat(), **review, "winners": winners}
        config.STRATEGY_FILE.parent.mkdir(parents=True, exist_ok=True)
        config.STRATEGY_FILE.write_text(json.dumps(strategy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        config.REPORT_FILE.write_text(_report(moment, rows, summary, review), encoding="utf-8")
        print(f"Weekly review done. New plan: {review['plan']}")
    except Exception as error:  # a failed review must never block the day's Short
        print(f"Weekly review skipped: {error}")
    return strategy
