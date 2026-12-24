"""Catches what is going viral right now among Hindi Shorts like ours: their titles, views, length and hashtags.

The writer copies what makes those titles work, never the words, the story or somebody else's characters. Every
upload then carries the viral hashtags that are true for our own video.

Until 23 Dec 2026 this read YouTube's "most popular" chart, but since 21 July 2025 that chart holds only trending
music, movies and games, so the writer was learning from the wrong videos. YouTube search finds the right ones. Each
search uses 1 of the 100 free searches a day that both channels share.

See today's list without making a video: python -m autopilot.trends"""
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

from googleapiclient.errors import HttpError

from . import config

# Other people's shows, characters and channels never reach our writer or our hashtags. In Aug 2024 the Delhi High
# Court ordered YouTube videos using the Taarak Mehta characters (animated ones too) taken down, and three copyright
# strikes can close a channel together with the channels linked to it.
NOT_OURS = re.compile(
    r"taa?rak ?mehta|tmkoc|jethalal|babita|daya ?ben|gokul ?dham|popatlal|\bbhide\b|tapu ?sena|mr\.? ?beast|"
    r"motu ?patlu|shin ?-?chan|doraemon|nobita|chh?ota ?bheem|\bben ?10\b|naruto|\bgoku\b|tom (and|&|aur|n) jerry|"
    r"\boggy\b|pokemon|spider ?-?man|marvel|disney|pixar|carry ?minati|bhuvan ?bam|bb ?ki ?vines|chanchlani|"
    r"scary ?teacher|ronaldo|ishowspeed|tung ?tung|तारक ?मेहता|जेठालाल|बबीता|मोटू ?पतलू|शिनचैन|डोरेमोन|छोटा ?भीम",
    re.IGNORECASE)
# Baby songs go viral too (6 of the first 40 found, both top spots), but they are for toddlers, not for our viewers
BABY_SONGS = re.compile(r"rhyme|nursery|balgeet|(baby|kids?) ?songs?|बाल ?गीत", re.IGNORECASE)
MAX_SECONDS = 180  # a Short is at most 3 minutes
MAX_PER_CHANNEL = 3  # one busy channel cannot fill the list

_VIRAL: list[dict] = []  # this run's viral Shorts, most viewed first: filled by popular_titles(), read below it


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


def _view_count(video: dict) -> int:
    return int(video.get("statistics", {}).get("viewCount", 0))


def _hint(label: str, call, *args) -> list:
    """Trends are only a hint: a call that fails gives nothing and never stops the day's video."""
    try:
        return call(*args)
    except HttpError as error:
        print(f"{label} unavailable: {error.status_code} {error.reason}"[:200])
    except Exception as error:  # noqa: BLE001
        print(f"{label} unavailable: {type(error).__name__}")
    return []


def _search(youtube, query: str) -> list[str]:
    """The ids of the last days' most-viewed Shorts for one search."""
    since = datetime.now(timezone.utc) - timedelta(days=config.TREND_DAYS)
    response = youtube.search().list(
        part="id",
        q=query,
        type="video",
        videoDuration="short",
        order="viewCount",
        publishedAfter=since.strftime("%Y-%m-%dT%H:%M:%SZ"),
        regionCode=config.REGION,
        relevanceLanguage="hi",
        maxResults=50,
    ).execute()
    return [item["id"]["videoId"] for item in response.get("items", []) if "videoId" in item.get("id", {})]


def _details(youtube, ids: list[str]) -> list[dict]:
    """At most 50 ids at a time."""
    response = youtube.videos().list(part="snippet,contentDetails,statistics", id=",".join(ids)).execute()
    return response.get("items", [])


def _like_ours(snippet: dict) -> bool:
    """YouTube search also returns other languages and other kinds of video."""
    language = (snippet.get("defaultAudioLanguage") or snippet.get("defaultLanguage") or "").lower()
    if language and not language.startswith(("hi", "en")):
        return False
    text = " ".join([snippet.get("title", ""), snippet.get("description", ""), *snippet.get("tags", [])])
    hindi = language.startswith("hi") or re.search(r"[ऀ-ॿ]|hindi|desi", text, re.IGNORECASE)
    return bool(hindi and re.search(config.TREND_WORDS, text, re.IGNORECASE))


def _hashtags(snippet: dict) -> set[str]:
    """Hashtags that say something about a video: no #viral or #shorts, and nobody else's show or character."""
    text = f"{snippet.get('title', '')} {snippet.get('description', '')}"
    found = {tag.replace("_", "").lower() for tag in re.findall(r"#([0-9A-Za-z_]{3,30})\b", text)}
    return {tag for tag in found - config.SPAM_HASHTAGS - {"shorts", "short"} if not NOT_OURS.search(tag)}


def popular_titles(youtube, limit: int = 40) -> list[str]:
    """The last days' viral Hindi Shorts in our niche as "title (1.2M views, 47 s)", most viewed first. An empty list
    is a safe result."""
    _VIRAL.clear()
    ids = []
    for query in config.TREND_QUERIES:
        ids += _hint(f"Viral search '{query}'", _search, youtube, query)
    ids = list(dict.fromkeys(ids))
    videos = [video for start in range(0, len(ids), 50)
              for video in _hint("Viral video details", _details, youtube, ids[start:start + 50])]

    seen, per_channel = set(), Counter()
    for video in sorted(videos, key=_view_count, reverse=True):
        snippet = video.get("snippet", {})
        # Shown without its hashtags: the writer's own title must not have any (the upload adds them)
        title = " ".join(re.sub(r"#\S+", " ", snippet.get("title", "")).split()).strip(" |-")
        seconds = _seconds(video.get("contentDetails", {}).get("duration", ""))
        channel = snippet.get("channelId", "")
        if (_view_count(video) < config.TREND_MIN_VIEWS or seconds > MAX_SECONDS or not title
                or title.lower() in seen or per_channel[channel] >= MAX_PER_CHANNEL
                or NOT_OURS.search(snippet["title"]) or BABY_SONGS.search(snippet["title"])
                or not _like_ours(snippet)):
            continue
        seen.add(title.lower())
        per_channel[channel] += 1
        _VIRAL.append({
            "title": title, "views": _view_count(video), "seconds": seconds, "channel": channel,
            "hashtags": _hashtags(snippet),
            "tags": {tag.strip().lower() for tag in snippet.get("tags", [])[:15]
                     if 2 < len(tag.strip()) <= 40 and not NOT_OURS.search(tag)},
        })
    del _VIRAL[limit:]
    return [f"{short['title']} ({_views(short['views'])} views, {short['seconds']} s)" for short in _VIRAL]


def _most_used(field: str) -> list[str]:
    """Each channel votes once, so a channel with many Shorts cannot decide the list."""
    votes = Counter(word for word, _ in {(word, short["channel"]) for short in _VIRAL for word in short[field]})
    return [word for word, _ in sorted(votes.items(), key=lambda vote: (-vote[1], vote[0]))][:60]


def popular_tags() -> list[str]:
    """Search tags on those viral Shorts, most used first (after popular_titles() has run)."""
    return _most_used("tags")


def viral_hashtags() -> list[str]:
    """Hashtags on those viral Shorts, most used first, in small letters without the # (after popular_titles())."""
    return _most_used("hashtags")


def matching_hashtags(true_for_us: tuple[str, ...]) -> list[str]:
    """Those of the viral hashtags that are true for our video, in our spelling, most used first."""
    spelling = {name.lower(): f"#{name}" for name in true_for_us}
    return [spelling[tag] for tag in viral_hashtags() if tag in spelling]


def main() -> int:
    from . import youtube as youtube_api

    titles = popular_titles(youtube_api.service())
    ours = matching_hashtags(config.TRUE_HASHTAGS + getattr(config, "COMEDY_HASHTAGS", ()))
    print(f"{len(titles)} viral Shorts in the last {config.TREND_DAYS} days:")
    print("\n".join(titles) or "(nothing found)")
    print("Their hashtags: " + (" ".join(f"#{tag}" for tag in viral_hashtags()) or "(none)"))
    print("True for this channel: " + (" ".join(ours) or "(none)"))
    return 0 if titles else 1


if __name__ == "__main__":
    sys.exit(main())
