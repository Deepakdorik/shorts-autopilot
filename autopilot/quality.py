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


def problems(short: dict) -> list[str]:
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
