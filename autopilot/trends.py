"""Reads what is popular on YouTube right now: the most-viewed titles (with their views) and the tags those videos
use. The writer copies their PATTERNS (question style, hook words) and reuses tags that truly match our video,
never a title word for word."""
import re
from collections import Counter

from googleapiclient.errors import HttpError

from . import config

_TAGS: list[str] = []  # filled by popular_titles(), read by popular_tags()


def _seconds(iso_duration: str) -> int:
    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso_duration or "")
    if not match:
        return 10**6
    hours, minutes, seconds = (int(v or 0) for v in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def _views(number: int) -> str:
    for size, unit in ((1_000_000, "M"), (1_000, "K")):
        if number >= size:
            return f"{number / size:.1f}{unit}".replace(".0", "")
    return str(number)


def popular_titles(youtube, limit: int = 40) -> list[str]:
    """Popular titles with their views, short videos first. An empty list is a safe result."""
    videos = []
    for category in config.TREND_CATEGORY_IDS:
        try:
            response = youtube.videos().list(
                part="snippet,contentDetails,statistics",
                chart="mostPopular",
                regionCode=config.REGION,
                videoCategoryId=category,
                maxResults=50,
            ).execute()
        except HttpError as error:
            print(f"Trend chart {category} unavailable: {error.status_code}")
            continue
        except Exception as error:  # noqa: BLE001  trends are only a hint; they must never stop the day's video
            print(f"Trend chart {category} unavailable: {type(error).__name__}")
            continue
        videos.extend(response.get("items", []))

    videos.sort(key=lambda v: (
        _seconds(v.get("contentDetails", {}).get("duration", "")) > 180,
        -int(v.get("statistics", {}).get("viewCount", 0)),
    ))
    seen, ranked, tags = set(), [], Counter()
    for video in videos:
        snippet = video.get("snippet", {})
        title = snippet.get("title", "").strip()
        views = int(video.get("statistics", {}).get("viewCount", 0))
        for tag in snippet.get("tags", [])[:15]:
            tag = tag.strip().lower()
            if 2 < len(tag) <= 40:
                tags[tag] += 1 + views // 1_000_000
        if title and title not in seen:
            seen.add(title)
            ranked.append(f"{title} ({_views(views)} views)")
    _TAGS[:] = [tag for tag, _ in tags.most_common(60)]
    return ranked[:limit]


def popular_tags() -> list[str]:
    """Tags most used by today's popular videos (after popular_titles() has run)."""
    return list(_TAGS)
