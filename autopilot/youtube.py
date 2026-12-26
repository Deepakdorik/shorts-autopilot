"""Connects to the channel and uploads the finished Short."""
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from httplib2 import HttpLib2Error

from . import config

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
TOKEN_FILE = config.ROOT / "secrets" / "token.json"
RETRY_STATUSES = {500, 502, 503, 504}


def set_thumbnail(youtube, video_id: str, image_path: Path) -> bool:
    """Sets the custom thumbnail. Never fails the run: the video is already up."""
    for wait in (5, 20, 60, 0):  # right after an upload YouTube sometimes does not know the video yet
        try:
            youtube.thumbnails().set(videoId=video_id,
                                     media_body=MediaFileUpload(str(image_path), mimetype="image/jpeg")).execute()
            print("Custom thumbnail set")
            return True
        except Exception as error:  # noqa: BLE001
            passing = (error.status_code in RETRY_STATUSES | {404} if isinstance(error, HttpError)
                       else isinstance(error, (ConnectionError, TimeoutError, HTTPException, HttpLib2Error)))
            if not wait or not passing:
                print(f"Custom thumbnail not set: {error}")
                return False
            time.sleep(wait)
    return False


def service():
    raw = os.getenv("YOUTUBE_TOKEN_JSON")
    if not raw and TOKEN_FILE.exists():
        raw = TOKEN_FILE.read_text(encoding="utf-8")
    if not raw:
        raise RuntimeError("YouTube is not connected. Run: python -m autopilot.connect")
    credentials = Credentials.from_authorized_user_info(json.loads(raw), SCOPES)
    if not credentials.valid:
        credentials.refresh(Request())
    return build("youtube", "v3", credentials=credentials, cache_discovery=False)


def check_channel(youtube) -> None:
    """Stop unless the signed-in channel is the one this tool is allowed to post to."""
    items = youtube.channels().list(part="snippet", mine=True).execute().get("items", [])
    handles = [item["snippet"].get("customUrl", "").lower() for item in items]
    if config.CHANNEL_HANDLE not in handles:
        found = ", ".join(handle or "(no handle)" for handle in handles) or "no channel"
        raise RuntimeError(f"Wrong YouTube channel: expected {config.CHANNEL_HANDLE}, signed in to {found}")


# Popular question hashtags, added only when the title really asks that kind of question (unrelated hashtags
# count as misleading metadata under YouTube's spam policy)
QUESTION_TAGS = (
    (r"\b(kyun|kyon|why)\b", ("#Why", "#Kyun")),
    (r"\b(kaise|how)\b", ("#How", "#Kaise")),
    (r"\b(kahan|kaha|where)\b", ("#Where",)),
    (r"\b(possible|sambhav)\b", ("#Possible",)),
)
MONEY_TAGS = (r"\b(rupees?|rs\.?|paisa|paise|salary|money)\b", ("#Rupees", "#Paisa"))


def curiosity_tags(short: dict) -> list[str]:
    title = short.get("title", "")
    found = []
    for pattern, tags in (*QUESTION_TAGS, MONEY_TAGS):
        if re.search(pattern, title, re.IGNORECASE):
            found.extend(tags)
    return found


def upload_title(short: dict) -> str:
    """The title viewers see: the writer's line, then up to TITLE_HASHTAGS of today's viral hashtags. The saved title
    stays without them, so the repeat checks and the reports compare only the words."""
    title, added = short["title"].strip(), []
    for tag in short.get("viral_hashtags", []):
        word = tag[1:].lower()
        if any(word in other or other in word for other in added):
            continue  # "#Facts" says nothing new after "#ScienceFacts"
        if len(added) == config.TITLE_HASHTAGS or len(title) + 1 + len(tag) > 100:
            break
        title = f"{title} {tag}"
        added.append(word)
    return title[:100]


def hashtags(short: dict) -> list[str]:
    """Topic hashtags first (YouTube shows the first 3 above the title), then the viral ones that are true for our
    Shorts, then matching question tags, then the channel's own. At most 10 in all."""
    found, seen = [], set()
    for raw in [*short.get("hashtags", [])[:3], *short.get("viral_hashtags", [])[:3], *curiosity_tags(short),
                *config.BASE_HASHTAGS]:
        tag = "#" + re.sub(r"[^0-9A-Za-z]", "", raw)
        if len(tag) > 2 and tag.lower() not in seen:
            seen.add(tag.lower())
            found.append(tag)
    return found[:10]


def build_body(short: dict, publish_at: datetime | None = None) -> dict:
    sources = "\n".join(short["sources"][:4])
    tags = hashtags(short)
    description = (
        f"{' '.join(tags)}\n\n"
        f"{short['description'].strip()}\n\n"
        f"Sources:\n{sources}\n\n"
        "Script, narration and animation are made with AI tools and fact-checked against the sources above."
    )
    keywords = list(dict.fromkeys([*short["tags"], *(t[1:] for t in tags[:3])]))
    body = {
        "snippet": {
            "title": upload_title(short),
            "description": description[:4900],
            "tags": keywords[:15],
            "categoryId": config.YOUTUBE_CATEGORY_ID,
            "defaultLanguage": "hi",
            "defaultAudioLanguage": "hi",
        },
        "status": {
            "privacyStatus": config.PRIVACY_STATUS,
            "selfDeclaredMadeForKids": False,
            # The animations are clearly not realistic footage of real people, places or events.
            "containsSyntheticMedia": False,
            "embeddable": True,
        },
    }
    if publish_at:
        # Private now; YouTube itself makes it public at this time
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return body


def send(request) -> dict:
    """Sends a video to YouTube piece by piece. Making it takes minutes, and YouTube may have closed the unused line by
    then: two finished videos were lost that way (15 and 18 Dec 2026). So start on a fresh line, and after a drop ask
    YouTube how much arrived and go on from there; the same video is never posted twice."""
    response, failures = None, 0
    request.http.close()
    while response is None:
        try:
            _, response = request.next_chunk()
            failures = 0
        except (HttpError, HttpLib2Error, HTTPException, OSError) as error:
            if failures >= 5 or isinstance(error, HttpError) and error.status_code not in RETRY_STATUSES:
                raise
            failures += 1
            print(f"Upload interrupted ({type(error).__name__}); trying again in {2 ** failures} seconds")
            request.http.close()  # the library would keep using the dead line
            time.sleep(2 ** failures)
    return response


def upload(youtube, short: dict, video_path: Path, publish_at: datetime | None = None) -> str:
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    response = send(youtube.videos().insert(part="snippet,status", body=build_body(short, publish_at),
                                            media_body=media))
    if "id" not in response:
        raise RuntimeError(f"Upload returned no video id: {response}")
    return response["id"]


def go_live_time(moment: datetime, taken=()) -> datetime | None:
    """When the video should go public. None means right now (we are inside a good viewing window).
    GitHub sometimes starts the job hours late; a Short that goes live at 3 AM gets almost no first-hour views,
    so outside the windows it is scheduled for the next one instead. It also keeps LIVE_GAP away from our other
    Shorts (taken: when those went or go public), so that two of them never compete for the same viewers."""
    if config.PRIVACY_STATUS != "public":
        return None

    def free(when: datetime) -> bool:
        return all(abs(when - other) >= config.LIVE_GAP for other in taken)

    now_is_free = free(moment)
    if now_is_free and any(start <= moment.hour < end for start, end in config.LIVE_WINDOWS):
        return None
    midnight = moment.replace(hour=0, minute=0, second=0, microsecond=0)
    for days in range(3):
        for start, end in sorted(config.LIVE_WINDOWS):
            for half_hour in range(2 * (end - start)):
                candidate = midnight + timedelta(days=days, hours=start, minutes=30 * half_hour)
                if candidate <= moment or not free(candidate):
                    continue
                if candidate - moment >= timedelta(minutes=20):
                    return candidate
                if now_is_free:  # too close to schedule (the upload itself takes minutes): just go live now
                    return None
    return None
