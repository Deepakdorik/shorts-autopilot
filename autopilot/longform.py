"""Makes and uploads one 3 to 4 minute landscape science video a day, with chapters and a custom thumbnail.

It uses the same rules as the Shorts: facts only from the sources, an independent fact-check (which also checks
the thumbnail words), no clickbait, and nothing is published if any check fails."""
import argparse
import json
import re
import sys
import time
from pathlib import Path

from . import config, history, landscape, quality, thumbnail

LONG_HISTORY = config.ROOT / "state" / "long-history.json"
# 20 scenes in Devanagari plus Roman captions is a long answer: 8,000 tokens could cut it off mid-JSON
LONG_TOKENS = 24000
MIN_WORDS, MAX_WORDS = 400, 650
MIN_SECTIONS, MAX_SECTIONS = 4, 6
MIN_SCENES, MAX_SCENES = 16, 32
CATEGORY_ID = "27"  # Education
BASE_HASHTAGS = ("#ScienceInHindi", "#SachMeinScience", "#Science")
USER_AGENT = "ShortsAutopilot/1.0 (long video)"
# quality.problems() is written for Shorts; these of its messages do not apply to long videos
SHORTS_ONLY = ("needs 5 to 8 scenes", "voice script should be", "title must be")

VISUAL = {
    "type": "object",
    "required": ["kind", "headline", "value", "unit", "items"],
    "properties": {
        "kind": {"type": "string", "enum": list(config.VISUAL_KINDS)},
        "headline": {"type": "string"},
        "value": {"type": "string"},
        "unit": {"type": "string"},
        "items": {"type": "array", "items": {
            "type": "object", "required": ["label", "amount"],
            "properties": {"label": {"type": "string"}, "amount": {"type": "number"}},
        }},
    },
}
SCENE = {
    "type": "object",
    "required": ["voice_text", "caption", "visual"],
    "properties": {"voice_text": {"type": "string"}, "caption": {"type": "string"}, "visual": VISUAL},
}
LONG_SCHEMA = {
    "type": "object",
    "required": ["topic", "title", "thumbnail_text", "thumbnail_badge", "description", "tags", "hashtags", "sections"],
    "properties": {
        "topic": {"type": "string"},
        "title": {"type": "string"},
        "thumbnail_text": {"type": "string"},
        "thumbnail_badge": {"type": "string"},
        "description": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "sections": {"type": "array", "items": {
            "type": "object", "required": ["heading", "scenes"],
            "properties": {"heading": {"type": "string"}, "scenes": {"type": "array", "items": SCENE}},
        }},
    },
}


# ---------- checks ----------

def all_scenes(video: dict) -> list[dict]:
    return [scene for section in video.get("sections", []) for scene in section.get("scenes", [])]


def problems(video: dict) -> list[str]:
    """Plain-code checks before any time is spent on voice and rendering."""
    sections = video.get("sections", [])
    scenes = all_scenes(video)
    issues = [issue for issue in quality.problems({"topic": video.get("topic", ""), "title": video.get("title", ""),
                                                   "scenes": scenes})
              if not issue.startswith(SHORTS_ONLY)]
    title = video.get("title", "").strip()
    if not 30 <= len(title) <= 80:
        issues.append(f"title must be 40 to 70 characters, got {len(title)}")
    if not MIN_SECTIONS <= len(sections) <= MAX_SECTIONS:
        issues.append(f"needs {MIN_SECTIONS} to {MAX_SECTIONS} sections, got {len(sections)}")
    for number, section in enumerate(sections, 1):
        if not section.get("heading", "").strip() or len(section["heading"].split()) > 6:
            issues.append(f"section {number} needs a heading of at most 5 words")
        if not 2 <= len(section.get("scenes", [])) <= 7:
            issues.append(f"section {number} needs 2 to 7 scenes")
    if not MIN_SCENES <= len(scenes) <= MAX_SCENES:
        issues.append(f"needs {MIN_SCENES} to {MAX_SCENES} scenes in all, got {len(scenes)}")
    words = sum(len(scene["voice_text"].split()) for scene in scenes)
    if not MIN_WORDS <= words <= MAX_WORDS:
        issues.append(f"voice script should be 450 to 580 words, got {words}")
    thumb, badge = video.get("thumbnail_text", "").strip(), video.get("thumbnail_badge", "").strip()
    if not thumb or len(thumb.split()) > 4 or len(thumb) > 24:
        issues.append("thumbnail_text must be 1 to 4 words and at most 24 characters")
    if len(badge) > 14:
        issues.append("thumbnail_badge must be at most 14 characters")
    if quality.CLICKBAIT.search(f"{thumb} {badge}"):
        issues.append("thumbnail words read as clickbait")
    blocked = quality.BLOCKED_TOPICS.search(" ".join([thumb, badge] + [s.get("heading", "") for s in sections]))
    if blocked:
        issues.append(f"blocked topic word: {blocked.group(0)}")
    return issues


def fact_check_input(video: dict) -> dict:
    """The fact-checker sees the thumbnail words too, so the thumbnail can never promise more than the video."""
    title = f'{video["title"]} (thumbnail says: "{video["thumbnail_text"]}" {video.get("thumbnail_badge", "")})'
    return {"title": title.strip(), "scenes": all_scenes(video)}


def can_upload(entries: list[dict], moment) -> tuple[bool, str]:
    if any(entry["date"] == moment.date().isoformat() for entry in entries):
        return False, "today's long video is already uploaded"
    return True, "long"


# ---------- writing ----------

def _pick(session, news: list[dict], past: list[str], feedback: str) -> dict:
    from . import brain

    news_block = "\n".join(f"{i}. {item['title']}: {item['summary'][:180]}" for i, item in enumerate(news))
    past_block = "\n".join(f"- {topic}" for topic in past[-300:]) or "(none yet)"
    return brain.ask(session, f"""Pick the science story for today's 3 to 4 minute YouTube video (a normal video, not a Short).
Choose the story that an ordinary Indian aged 16 to 30 would most want to know about and share: our body,
daily life, phones and tech, space, animals, food, weather or India. Skip narrow lab results that only experts
would care about, even if they are new.
Choose the story with the most depth: one that can be explained step by step in 4 to 6 parts, with a clear "why" and "how".

<science_news>
{news_block}
</science_news>

Already covered in long videos. Never repeat any of these:
<past_topics>
{past_block}
</past_topics>

{f'A previous attempt was rejected. Avoid this problem: {feedback}' if feedback else ''}

Return headline_index (the number of the chosen story), a short specific topic, and 2 English Wikipedia search terms
for the core science concepts, so there is enough source material for a 3 to 4 minute explanation.""", brain.PICK_SCHEMA)


def _write(session, pack: list[dict], feedback: str) -> dict:
    from . import brain

    kinds = ", ".join(config.VISUAL_KINDS)
    return brain.ask(session, f"""Write a 3 to 4 minute YouTube video (landscape, not a Short) using only facts from these sources.

{brain._pack_text(pack)}

{f'Fix this problem from the last attempt: {feedback}' if feedback else ''}

Rules:
- 4 to 6 sections. Each section has a heading (2 to 5 words, Roman Hinglish) used as a YouTube chapter, and 3 to 6 scenes.
  LENGTH MATTERS: aim for 5 sections x 4 scenes = 20 scenes, each scene's voice_text 24 to 30 words.
  Fewer than 16 scenes or fewer than 450 words in total is rejected.
- Section 1 opens with a hook in the first 10 seconds: a surprising true fact or question the video pays off later.
  Then each section answers one step (what, how, why, what it means). The last section sums up and ends with an easy
  question for viewers to answer in the comments. Do not ask for likes or subscribers.
- State only facts found in the sources. Add one or two original comparisons from everyday Indian life; their maths must be right.
- voice_text: spoken Hinglish in Devanagari script for a Hindi voice, 450 to 580 words across all scenes (about 3.5 minutes).
- caption: the same words in Roman-script Hinglish.
- visual.kind: one of {kinds}. Use at least 5 different kinds across the video, and match each to its content.
  big_number needs value and unit. bars and scale need 2 to 4 items with real comparable amounts in the same unit.
  timeline and flow need 3 to 4 items with short labels (amount 0). orbit needs 3 to 5 labels (amount 0).
  verdict needs value "TRUE" or "FALSE". particles is for mood scenes. Leave unused fields empty.
- visual.headline: at most 5 words, in Roman script. Item labels: at most 3 words.
- title: 40 to 70 characters in Roman Hinglish with the main search keyword early. Make people curious with a surprising
  TRUE detail or question that the video fully answers. No ALL CAPS words, no emoji, no hashtags, no "shocking",
  "100%" or "you won't believe".
- thumbnail_text: 2 to 4 punchy words (at most 24 characters) for the thumbnail, true to the video, for example
  "EK CHAMMACH KA WAJAN". thumbnail_badge: at most 14 characters, usually the key number from the sources with its
  unit (for example "1 ARAB TON"), or empty. Both must be honest: the video must prove them.
- description: 3 short lines in Roman Hinglish that say what the viewer will learn. No links.
- tags: 8 to 12 search phrases people type, mixing English and Hinglish.
- hashtags: 3 specific CamelCase hashtags about this exact topic (for example "#NeutronStar"). Do not use #Shorts.""",
                     LONG_SCHEMA, LONG_TOKENS)


# Problems a second pass over the same draft can fix (length, scene counts, chart items).
# Blocked topics, clickbait and repeats are never "fixed": that draft is dropped.
REVISABLE = ("needs ", "voice script should be", "section ", "scene ", "use at least", "thumbnail_text", "thumbnail_badge",
             "title must be")
MAX_REVISIONS = 2


def revisable(issues: list[str]) -> bool:
    return bool(issues) and all(issue.startswith(REVISABLE) for issue in issues)


def _revise(session, pack: list[dict], video: dict, issues: list[str]) -> dict:
    from . import brain

    draft = {key: video[key] for key in LONG_SCHEMA["required"] if key in video}
    return brain.ask(session, f"""This draft of a 3 to 4 minute YouTube video failed these checks:
{chr(10).join('- ' + issue for issue in issues)}

Return the full corrected video. Keep the same topic and title idea. Fix every listed problem:
if it is too short, add scenes and words that explain the how and why more clearly. Use only facts found in the
sources below or already in the draft. Aim for 5 sections x 4 scenes = 20 scenes, each voice_text 24 to 30 words.
Keep every other rule the draft already follows (Devanagari voice_text, Roman captions, honest title and thumbnail).

<draft>
{json.dumps(draft, ensure_ascii=False)}
</draft>

{brain._pack_text(pack)}""", LONG_SCHEMA, LONG_TOKENS)


def create_video(session, entries: list[dict], used_urls: set[str]) -> dict:
    from . import brain, sources

    news = [item for item in sources.headlines(session) if item.get("url") not in used_urls]
    if not news:
        raise RuntimeError("No new science news could be read")
    past = [f"{entry['topic']} ({entry.get('title', '')})" for entry in entries]
    feedback = ""
    for attempt in range(1, config.MAX_ATTEMPTS + 1):
        print(f"Long video attempt {attempt}: choosing and writing")
        try:
            pick = _pick(session, news, past, feedback)
            if not 0 <= pick["headline_index"] < len(news):
                raise brain.BadAnswer("headline_index is out of range")
            headline = news[pick["headline_index"]]
            repeat = history.repeat_problem(entries, pick["topic"])
            if repeat:
                feedback = f"Topic rejected because {repeat}. Choose a completely different subject."
                print(f"Rejected as a repeat: {feedback}")
                continue
            pack = sources.build_pack(session, headline, pick["wikipedia_terms"])
            if len(pack) < 2:
                feedback = f"Not enough source material for: {headline['title']}. Choose another story."
                print(f"Rejected: {feedback}")
                continue
            video = _write(session, pack, feedback)
            issues = problems(video)
            for revision in range(1, MAX_REVISIONS + 1):
                if not revisable(issues):
                    break
                print(f"Revising draft ({revision}): {'; '.join(issues)}")
                video = _revise(session, pack, video, issues)
                issues = problems(video)
            video["news_url"] = headline.get("url", "")
            repeat = history.repeat_problem(entries, video.get("title", ""))
            if repeat:
                issues.append(f"title {repeat}")
            if issues:
                feedback = "; ".join(issues)
                print(f"Rejected by quality check: {feedback}")
                continue
            verdict = brain.fact_check(session, fact_check_input(video), pack)
        except brain.BadAnswer as error:
            feedback = f"The last answer was unusable: {error}"
            print(f"Rejected: {feedback}")
            continue
        print(f"Fact-check: {'approved' if verdict['approved'] else 'not approved'}, "
              f"{len(verdict['problems'])} problems, {len(verdict['supporting_urls'])} matching sources")
        if verdict["approved"] and len(verdict["supporting_urls"]) >= 2:
            video["sources"] = verdict["supporting_urls"]
            return video
        feedback = "; ".join(verdict["problems"]) or "Not enough sources support the script."
        print(f"Rejected by fact-check: {feedback}")
    raise RuntimeError(f"No long video passed the checks after {config.MAX_ATTEMPTS} attempts")


# ---------- voice ----------

def synthesize(video: dict) -> list:
    """Two voice requests per video (one per half) keep it inside the free daily limit."""
    from . import voice

    scenes = all_scenes(video)
    if config.TTS_PROVIDER == "dry":
        return [voice._dry(scene["caption"]) for scene in scenes]
    middle = len(scenes) // 2
    clips = []
    for half in (scenes[:middle], scenes[middle:]):
        narration = voice._gemini("\n".join(scene["voice_text"].strip() for scene in half))
        clips.extend(voice.split_scenes(narration, [len(scene["voice_text"]) for scene in half]))
    return clips


# ---------- upload ----------

def chapters(headings: list[str], starts: list[float], total: float | None = None) -> str:
    """YouTube chapters: start at 0:00, at least 3, each at least 10 seconds. Returns "" if that is not possible."""
    ends = list(starts[1:]) + ([total] if total else [])
    if len(starts) < 3 or starts[0] != 0 or any(end - start < 10 for start, end in zip(starts, ends)):
        return ""
    return "\n".join(f"{int(start) // 60}:{int(start) % 60:02d} {heading.strip()}" for heading, start in zip(headings, starts))


def _hashtags(video: dict) -> list[str]:
    found, seen = [], set()
    for raw in [*video.get("hashtags", [])[:3], *BASE_HASHTAGS]:
        tag = "#" + re.sub(r"[^0-9A-Za-z]", "", raw)
        if len(tag) > 2 and tag.lower() not in seen and tag.lower() != "#shorts":
            seen.add(tag.lower())
            found.append(tag)
    return found


def build_body(video: dict, chapter_text: str) -> dict:
    tags = _hashtags(video)
    parts = [video["description"].strip()]
    if chapter_text:
        parts.append(f"Chapters:\n{chapter_text}")
    parts.append("Sources:\n" + "\n".join(video["sources"][:4]))
    parts.append("Script, narration and animation are made with AI tools and fact-checked against the sources above.")
    parts.append(" ".join(tags))
    keywords = list(dict.fromkeys([*video["tags"], *(tag[1:] for tag in tags[:3])]))
    return {
        "snippet": {
            "title": video["title"].strip()[:100],
            "description": "\n\n".join(parts)[:4900],
            "tags": keywords[:15],
            "categoryId": CATEGORY_ID,
            "defaultLanguage": "hi",
            "defaultAudioLanguage": "hi",
        },
        "status": {
            "privacyStatus": config.PRIVACY_STATUS,
            "selfDeclaredMadeForKids": False,
            # Clearly animated explainers, not realistic footage of real people, places or events
            "containsSyntheticMedia": False,
            "embeddable": True,
        },
    }


def upload(youtube, video: dict, video_path: Path, thumb_path: Path, chapter_text: str) -> str:
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    from .youtube import RETRY_STATUSES

    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=build_body(video, chapter_text), media_body=media)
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
    video_id = response["id"]
    try:
        youtube.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(thumb_path), mimetype="image/jpeg")).execute()
        print("Custom thumbnail set")
    except HttpError as error:  # the video is already live; a missing thumbnail must not lose it
        print(f"Thumbnail not set ({error.status_code}); YouTube will pick a frame instead")
    return video_id


def record(entries: list[dict], moment, video: dict, video_id: str) -> None:
    entries.append({
        "date": moment.date().isoformat(),
        "slot": "long",
        "topic": video["topic"],
        "format": "long",
        "title": video["title"],
        "video_id": video_id,
        "sources": video["sources"],
        "news_url": video.get("news_url", ""),
    })
    history.save(entries, LONG_HISTORY)


# ---------- run ----------

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Make and upload one 3 to 4 minute science video")
    parser.add_argument("--fixture", type=Path, help="render this saved script instead of calling Gemini")
    parser.add_argument("--no-upload", action="store_true", help="make the video but do not publish it")
    args = parser.parse_args(argv)
    if args.fixture:
        args.no_upload = True  # A saved test script must never reach the channel

    moment = history.now()
    entries = history.load(LONG_HISTORY)
    if not args.no_upload:
        allowed, reason = can_upload(entries, moment)
        if not allowed:
            print(f"Nothing to do: {reason}")
            return 0

    youtube = None
    if args.fixture:
        video = json.loads(args.fixture.read_text(encoding="utf-8"))
        issues = problems(video)
        if issues:
            print("Fixture failed checks: " + "; ".join(issues))
            return 1
        video.setdefault("sources", [])
    else:
        import requests

        from . import youtube as youtube_api

        session = requests.Session()
        session.headers["User-Agent"] = USER_AGENT
        youtube = youtube_api.service()
        youtube_api.check_channel(youtube)
        short_entries = history.load()
        used = {entry.get("news_url", "") for entry in entries + short_entries[-14:]}
        video = create_video(session, entries, used)

    stamp = moment.strftime("%Y%m%d-%H%M")
    video_path = config.OUTPUT_DIR / f"long-{stamp}.mp4"
    thumb_path = config.OUTPUT_DIR / f"long-{stamp}-thumb.jpg"
    clips = synthesize(video)
    seconds, starts = landscape.render(video, clips, video_path)
    thumbnail.make(video, thumb_path)
    chapter_text = chapters([section["heading"] for section in video["sections"]], starts, seconds)
    video_path.with_suffix(".json").write_text(json.dumps(video, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rendered {video_path} ({seconds:.1f}s, {len(video['sections'])} chapters): {video['title']}")

    if args.no_upload:
        return 0

    video_id = upload(youtube, video, video_path, thumb_path, chapter_text)
    record(entries, moment, video, video_id)
    print(f"Uploaded: https://www.youtube.com/watch?v={video_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
