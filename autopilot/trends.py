"""Reads what is popular on YouTube. Only titles are used, as a signal for topics."""
import re

from googleapiclient.errors import HttpError

from . import config


def _seconds(iso_duration: str) -> int:
    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso_duration or "")
    if not match:
        return 10**6
    hours, minutes, seconds = (int(v or 0) for v in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def popular_titles(youtube, limit: int = 40) -> list[str]:
    """Return popular titles, short videos first. An empty list is a safe result."""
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
        videos.extend(response.get("items", []))

    seen, ranked = set(), []
    videos.sort(key=lambda v: (
        _seconds(v.get("contentDetails", {}).get("duration", "")) > 180,
        -int(v.get("statistics", {}).get("viewCount", 0)),
    ))
    for video in videos:
        title = video["snippet"]["title"].strip()
        if title not in seen:
            seen.add(title)
            ranked.append(title)
    return ranked[:limit]
