"""Checks every script with plain code before any money is spent on rendering."""
import re

from . import config

BLOCKED_TOPICS = re.compile(
    r"\b(cure|treatment|remedy|vaccine|cancer|diabetes|diet|weight loss|invest|stock market|crypto|loan|"
    # Medical and health topics, in English and Hinglish (health advice is never made)
    r"diseases?|illness(es)?|infections?|infectious|virus(es)?|coronavirus|covid|pandemic|epidemic|"
    r"medicines?|medications?|medical|drugs?|pills?|therap(y|ies)|symptoms?|surgery|hospital|patients?|"
    r"heart attack|blood pressure|cholesterol|obesity|pregnan(t|cy)|"
    r"dawai|dawa|ilaaj|ilaj|bimari|beemari|nuskha|nuske|"
    r"election|modi|bjp|congress|hindu|muslim|christian|caste|war|terror|murder|suicide|rape|"
    r"earthquake victims|crash victims)\b",
    re.IGNORECASE,
)
CLICKBAIT = re.compile(r"(you won'?t believe|shocking|100% real|guaranteed|must watch)", re.IGNORECASE)


DEVANAGARI = re.compile(r"[ऀ-ॿ]")
CARD_LINES = {"tip": (1, 2), "steps": (2, 3), "number": (1, 2), "wrong_right": (2, 2), "word": (2, 2)}


def story_problems(short: dict) -> list[str]:
    """Checks for a cartoon story Short (style "story")."""
    issues = []
    scenes = short.get("scenes", [])
    title = short.get("title", "").strip()
    cast = short.get("cast", [])
    if not 7 <= len(scenes) <= 11:
        issues.append(f"needs 7 to 10 short scenes, got {len(scenes)}")
    if not 20 <= len(title) <= 70:
        issues.append(f"title must be 35 to 58 characters, got {len(title)}")
    if "#" in title or CLICKBAIT.search(title):
        issues.append("title reads as clickbait or contains a hashtag")
    if scenes and (scenes[-1]["setting"] != "black" or scenes[-1]["speaker"] != "narrator"
                   or len(scenes[-1]["caption"].split()) > 16):
        issues.append("the last scene must be a black narrator scene: the answer in one punchy line of at most "
                      "14 words")
    for number, scene in enumerate(scenes, 1):
        if len(scene["voice_text"].split()) > 24:
            issues.append(f"scene {number}: at most 22 words per scene; split it and add a reaction in between")
    if not 2 <= len(set(cast)) <= 3 or not {"learner", "guide"} <= set(cast):
        issues.append("cast must be learner and guide, and optionally friend")
    thumb = short.get("thumbnail_text", "").strip()
    if not thumb or len(thumb.split()) > 4 or len(thumb) > 24 or CLICKBAIT.search(thumb) or "#" in thumb:
        issues.append("thumbnail_text must be 2 to 4 honest words, at most 22 characters, no clickbait words")
    cards = [scene.get("card", {}) for scene in scenes]
    on_screen = [short.get("topic", ""), title, thumb, short.get("description", "")] + [s["caption"] for s in scenes]
    on_screen += [" ".join([card.get("heading", ""), *card.get("lines", [])]) for card in cards]
    blocked = BLOCKED_TOPICS.search(" ".join(on_screen))
    if blocked:
        issues.append(f"blocked topic word: {blocked.group(0)}")
    words = sum(len(s["voice_text"].split()) for s in scenes)
    if not 65 <= words <= 110:
        issues.append(f"voice script should be 75 to 100 words (a 30 to 40 second Short), got {words}")
    if scenes and scenes[0]["setting"] == "black":
        issues.append("scene 1 must not be black: open on a character already reacting (half the viewers swipe "
                      "away in the first second)")
    places = {s["setting"] for s in scenes if s["setting"] != "black"}
    if len(places) > 2:
        issues.append("use at most 2 places (black scenes do not count)")
    if not places:
        issues.append("the characters must appear: only the opening or ending can be black")
    if sum(s["setting"] == "black" for s in scenes) > 2:
        issues.append("use at most 2 black scenes")
    if sum(card.get("kind", "none") != "none" for card in cards) > 2:
        issues.append("use at most 2 cards")
    if cards and cards[0].get("kind", "none") != "none":
        issues.append("scene 1 must use card kind none (the title shows there)")
    if sum(s["speaker"] != "narrator" for s in scenes) < 2:
        issues.append("the characters need at least 2 lines of their own")
    for number, scene in enumerate(scenes, 1):
        card = scene.get("card", {})
        kind = card.get("kind", "none")
        if not scene["voice_text"].strip() or not scene["caption"].strip():
            issues.append(f"scene {number} has no speech or caption")
        if scene["speaker"] != "narrator" and scene["speaker"] not in cast:
            issues.append(f"scene {number}: {scene['speaker']} speaks but is not in the cast")
        if DEVANAGARI.search(" ".join([scene["caption"], card.get("heading", ""), *card.get("lines", [])])):
            issues.append(f"scene {number}: caption and card must be in Roman script")
        if scene["setting"] == "black" and (scene["speaker"] != "narrator" or kind != "none"):
            issues.append(f"scene {number}: a black scene is the narrator only, with no card")
        if kind != "none":
            lines = [line for line in card.get("lines", []) if line.strip()]
            low, high = CARD_LINES[kind]
            if not low <= len(lines) <= high:
                issues.append(f"scene {number}: a {kind} card needs {low} to {high} lines, got {len(lines)}")
            if any(len(line) > 60 for line in lines) or len(card.get("heading", "")) > 34:
                issues.append(f"scene {number}: card text is too long")
            if kind == "number" and lines and len(lines[0]) > 12:
                issues.append(f"scene {number}: the number card's first line must be at most 12 characters")
    return issues


def problems(short: dict) -> list[str]:
    if short.get("style") == "story":
        return story_problems(short)
    issues = []
    scenes = short.get("scenes", [])
    title = short.get("title", "").strip()

    if not 5 <= len(scenes) <= 8:
        issues.append(f"needs 5 to 8 scenes, got {len(scenes)}")
    if not 20 <= len(title) <= 70:
        issues.append(f"title must be 35 to 60 characters, got {len(title)}")
    if "#" in title:
        issues.append("no hashtags in the title")
    if CLICKBAIT.search(title):
        issues.append("title reads as clickbait")

    combined = " ".join([short.get("topic", ""), title] + [s["caption"] for s in scenes])
    blocked = BLOCKED_TOPICS.search(combined)
    if blocked:
        issues.append(f"blocked topic word: {blocked.group(0)}")

    words = sum(len(s["voice_text"].split()) for s in scenes)
    if not 70 <= words <= 140:
        issues.append(f"voice script should be 90 to 125 words, got {words}")
    if len({s["visual"]["kind"] for s in scenes}) < 3:
        issues.append("use at least 3 different visual kinds")

    for number, scene in enumerate(scenes, 1):
        visual = scene["visual"]
        kind, items = visual["kind"], visual["items"]
        if not scene["voice_text"].strip() or not scene["caption"].strip():
            issues.append(f"scene {number} has no speech or caption")
        if kind == "big_number" and not visual["value"].strip():
            issues.append(f"scene {number}: big_number needs a value")
        if kind in ("bars", "scale"):
            if not 2 <= len(items) <= 4:
                issues.append(f"scene {number}: {kind} needs 2 to 4 items")
            elif any(item["amount"] <= 0 for item in items):
                issues.append(f"scene {number}: {kind} needs positive amounts")
        if kind in ("timeline", "flow") and not 3 <= len(items) <= 4:
            issues.append(f"scene {number}: {kind} needs 3 to 4 items")
        if kind == "orbit" and not 3 <= len(items) <= 5:
            issues.append(f"scene {number}: orbit needs 3 to 5 items")
        if kind == "verdict" and visual["value"].upper() not in ("TRUE", "FALSE"):
            issues.append(f"scene {number}: verdict must be TRUE or FALSE")
    return issues
