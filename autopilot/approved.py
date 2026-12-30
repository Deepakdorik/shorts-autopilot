"""Uploads one specially made Short, exactly the file the owner has watched and said yes to.

  python -m autopilot.approved NAME FOLDER           checks everything and uploads it
  python -m autopilot.approved NAME FOLDER --check   only checks, uploads nothing

approved/NAME.json holds its words, its sources and the fingerprint (md5) of the video; FOLDER holds trial.mp4 and
trial-thumb.jpg. Another file than the approved one is refused. It comes on top of the two daily Shorts, in a good viewing
hour and away from them."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from . import config, history, science3d, trends

FOLDER = config.ROOT / "approved"


def words(name: str, folder: Path = FOLDER) -> dict:
    if not re.fullmatch(r"[a-z0-9-]+", name):
        raise ValueError(f"Not a name: {name}")
    return json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))


def problems(story: dict, name: str, video: Path, thumb: Path, entries: list[dict]) -> list[str]:
    """Why this must not be uploaded; an empty list means it may."""
    if any(entry.get("approved") == name for entry in entries):
        return ["it is already on the channel"]
    found = []
    if not video.is_file() or hashlib.md5(video.read_bytes()).hexdigest() != story["md5"]:
        found.append("this is not the approved video")
    if not thumb.is_file() or not 0 < thumb.stat().st_size < 2_000_000:
        found.append("the cover is missing or too big")
    if not story["sources"]:
        found.append("no sources")
    repeat = history.repeat_problem(entries, story["title"])
    return found + ([repeat] if repeat else [])


def post(name: str, folder: Path, only_check: bool = False) -> None:
    from . import youtube as youtube_api

    story, moment, entries = words(name), history.now(), history.load()
    video, thumb = folder / "trial.mp4", folder / "trial-thumb.jpg"
    found = problems(story, name, video, thumb, entries)
    if found:
        raise RuntimeError("Not uploaded: " + "; ".join(found))
    publish_at = youtube_api.go_live_time(moment, history.public_times(entries))
    when = f"{publish_at:%a %d %b %I:%M %p} India time" if publish_at else "right away"
    print(f"Checked: the approved video, its cover and its sources. Goes public: {when}")
    if only_check:
        science3d.check_words(youtube_api.build_body(story, publish_at)["snippet"])
        return
    youtube = youtube_api.service()
    youtube_api.check_channel(youtube)
    print("\n".join(f"  viral now: {title}" for title in trends.popular_titles(youtube)[:10]))
    story["viral_hashtags"] = trends.matching_hashtags(config.TRUE_HASHTAGS)
    science3d.check_words(youtube_api.build_body(story, publish_at)["snippet"])
    video_id = youtube_api.upload(youtube, story, video, publish_at)
    history.record(entries, moment, {**story, "approved": name}, video_id, public=publish_at)
    print(f"Uploaded: https://www.youtube.com/shorts/{video_id} (goes public: {when})")
    youtube_api.set_thumbnail(youtube, video_id, thumb)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Upload an approved science Short")
    parser.add_argument("name")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    post(args.name, args.folder, args.check)
    return 0


if __name__ == "__main__":
    sys.exit(main())
