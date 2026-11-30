"""Connects to the channel and uploads the finished Short."""
import json
import os
import re
import time
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from . import config

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
TOKEN_FILE = config.ROOT / "secrets" / "token.json"
RETRY_STATUSES = {500, 502, 503, 504}


def set_thumbnail(youtube, video_id: str, image_path: Path) -> bool:
    """Sets the custom thumbnail. Never fails the run: the video is already up."""
    try:
        youtube.thumbnails().set(videoId=video_id,
                                 media_body=MediaFileUpload(str(image_path), mimetype="image/jpeg")).execute()
        print("Custom thumbnail set")
        return True
    except Exception as error:  # noqa: BLE001
        print(f"Custom thumbnail not set: {error}")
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


def hashtags(short: dict) -> list[str]:
    """Topic hashtags first (YouTube shows the first 3 above the title), then matching question tags,
    then the channel's own. At most 10 in all (YouTube ignores every hashtag past 15)."""
    found, seen = [], set()
    for raw in [*short.get("hashtags", [])[:3], *curiosity_tags(short), *config.BASE_HASHTAGS]:
        tag = "#" + re.sub(r"[^0-9A-Za-z]", "", raw)
        if len(tag) > 2 and tag.lower() not in seen:
            seen.add(tag.lower())
            found.append(tag)
    return found[:10]


def build_body(short: dict) -> dict:
    sources = "\n".join(short["sources"][:4])
    tags = hashtags(short)
    description = (
        f"{' '.join(tags)}\n\n"
        f"{short['description'].strip()}\n\n"
        f"Sources:\n{sources}\n\n"
        "Script, narration and animation are made with AI tools and fact-checked against the sources above."
    )
    keywords = list(dict.fromkeys([*short["tags"], *(t[1:] for t in tags[:3])]))
    return {
        "snippet": {
            "title": short["title"].strip()[:100],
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


def upload(youtube, short: dict, video_path: Path) -> str:
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=build_body(short), media_body=media)
    response, failures = None, 0
    while response is None:
        try:
            _, response = request.next_chunk()
            failures = 0
        except HttpError as error:
            if error.status_code not in RETRY_STATUSES or failures >= 5:
                raise
            failures += 1
            time.sleep(2 ** failures)
    if "id" not in response:
        raise RuntimeError(f"Upload returned no video id: {response}")
    return response["id"]
