"""3D science Shorts (the user's choice for every daily video since 25 Dec 2026): Kabir runs into an everyday mystery,
Zoya shrinks them both, and they jump inside the thing to see the real answer happen.

  python -m autopilot.science3d write WORK [--trial]    question, sources, story, fact-check -> WORK/daily.json
  python -m autopilot.science3d send WORK VIDEO THUMB   last checks and the upload

The voices, the pictures and the sound are made in between by the studio in the cartoon-autopilot project
(python -m autopilot.film voice / draw / sound / finish), see .github/workflows/daily-shorts.yml."""
import argparse
import json
import random
import re
import sys
from pathlib import Path

from . import brain, history, quality, trends

# What the studio can draw (studio/inside.js); tests/test_science3d.py compares the lists when the studio is there
WORLDS = {
    "box": "inside a closed thing or machine: cooker, fridge, phone, fruit, battery, wall",
    "pipe": "inside a tube with flow: pipe, straw, wire, blood vessel, windpipe, engine",
    "water": "under water or inside any liquid: sea, glass of water, tea, milk, oil",
    "sky": "in the air: weather, wind, clouds, flying, smells in a room",
    "ground": "in or on soil, sand, grass, dough or skin",
    "body": "inside a living body: stomach, eye, ear, muscle, brain",
    "space": "outer space: sun, moon, stars, satellites",
    "circuit": "inside electronics: chip, screen, charger, router, remote",
}
HUES = ("red", "orange", "yellow", "green", "blue", "purple", "pink", "grey", "brown", "white")
CROWDS = {
    "heat": "heat", "cold": "cold or ice", "water": "water, tears, sweat", "steam": "steam", "air": "air, oxygen, wind",
    "gas": "any other gas or bubbles", "smell": "smell particles", "spark": "electricity, electrons",
    "signal": "WiFi, radio, nerve signals, data", "light": "light, sun rays", "sound": "sound waves",
    "germ": "bacteria, yeast, tiny living things", "dust": "dust, smoke, soil", "salt": "salt or crystals",
    "sugar": "sugar, starch, food", "metal": "metal, magnets", "oil": "oil, fat, wax", "soap": "soap, foam",
    "cell": "body cells, blood", "acid": "acid, sour juice, chemicals",
}
STEPS = {
    "wander": "drift around calmly", "trap": "are locked in and hit the walls", "flow": "stream from left to right",
    "push": "push hard together against one wall", "stick": "cling together in a ball",
    "split": "divide into two sides", "rise": "go up", "sink": "sink down", "spin": "circle around the middle",
    "vanish": "get pulled into the middle and disappear", "fast": "race around wildly", "slow": "almost freeze",
    "grow": "swell up together", "burst": "explode outwards", "wave": "move as a wave", "bounce": "bounce up and down",
}
HERO, SMART = "kabir", "zoya"  # always the same two inside the lens, so viewers get to know them
THIRD = {  # one more family member outside, a different one each time
    "mummy": "his mother, sharp taunts, always right in the end",
    "papa": "his father, thinks he knows everything, is wrong and proud of it",
    "dadi": "his grandmother, sweet face, savage one-liners",
    "pooja": "his sister, cannot believe this family",
    "aunty": "the nosy neighbour, gossip and drama",
}
VOICES = {"kabir": "Puck", "zoya": "Aoede", "mummy": "Gacrux", "papa": "Algenib", "dadi": "Vindemiatrix",
          "pooja": "Leda", "aunty": "Pulcherrima"}
BEATS = ("hook", "stop", "talk", "worse", "climax", "twist", "end")
FACES = ("neutral", "happy", "smug", "angry", "shocked", "scared", "worried", "firm", "laugh", "sly")
ACTS = ("say", "explain", "point", "stop", "fear", "shout", "facepalm", "hips", "think", "laugh", "celebrate", "dance",
        "run", "jump", "hide", "fan", "cough", "faint", "angry")
LINES, WORDS, INSIDE = (8, 12), (48, 86), (3, 6)
SECONDS = (18, 75)  # the finished video, checked by the studio's own checks
REMEMBER = (("याद रखना!", "Yaad rakhna!"), ("तीन बातें!", "Teen baatein!"), ("मतलब समझे?", "Matlab samjhe?"))


def _object(**fields) -> dict:
    return {"type": "object", "required": list(fields), "properties": fields}


TEXT = {"type": "string"}


def _enum(names) -> dict:
    return {"type": "string", "enum": list(names)}


def _list(item: dict) -> dict:
    return {"type": "array", "items": item}


LINE = _object(beat=_enum(BEATS), who=_enum(VOICES), voice=TEXT, text=TEXT, style=TEXT, face=_enum(FACES),
               act=_enum(ACTS), to=_enum((*VOICES, "danger", "viewer")), others=_enum(FACES), sticker=TEXT,
               inside={"type": "boolean"}, step=_enum(STEPS), number_big=TEXT, number_label=TEXT)
SCHEMA = _object(
    topic=TEXT, title=TEXT, hook_top=TEXT, hook_big=TEXT, emoji=TEXT, place=_enum(("hall", "kitchen")),
    world=_enum(WORLDS), hue=_enum(HUES), crowd=_enum(CROWDS), crowd_name=TEXT,
    rival=_enum(("none", *CROWDS)), rival_name=TEXT, lines=_list(LINE),
    recap=_list(_object(voice=TEXT, text=TEXT)), ask_top=TEXT, ask_big=TEXT, description=TEXT, tags=_list(TEXT), hashtags=_list(TEXT))


# ---------- the writer ----------
def third_person(entries: list[dict]) -> str:
    """The family member who was away the longest."""
    past = [entry.get("third") for entry in entries if entry.get("third") in THIRD]
    return min(THIRD, key=lambda name: max((spot for spot, used in enumerate(past) if used == name), default=-1))


def _rules(third: str) -> str:
    def table(rows: dict) -> str:
        return "; ".join(f"{name} = {about}" for name, about in rows.items())

    return f"""The people (always use these three, nobody else):
- kabir: boy of 14, lazy, cheeky, scared, wrong ideas. He starts and ends the video.
- zoya: 18, big glasses, clever, bossy, has a magic lens that shrinks people. She gives the real answer.
- {third}: {THIRD[third]}. Speaks only outside the thing, never inside it.

How to write it:
- lines: {LINES[0] + 1} to {LINES[1] - 1} lines, {WORDS[0] + 7} to {WORDS[1] - 8} spoken words in total (count them). One line is one breath: 3 to 11
  words. Quick ping-pong. Every line either makes people laugh or shows something new; no textbook sentence.
- beat, in this fixed order:
  1. "hook" (exactly the first line, kabir, at most 8 words): a QUESTION he shouts because something strange is happening
     to him RIGHT NOW ("Cooker chilla raha! Yeh phatega kya?", "Fridge ke peeche heater kisne lagaya?"). It ends with a
     question mark. Never only tell what happened: a question keeps people, a statement lets them go. No greeting.
  2. "stop" (exactly the second line, zoya or {third}, at most 7 words): a loud reaction.
  3. "talk" (exactly 1 line outside, zoya): she says they jump inside, in at most 7 words. Kabir's wrong idea comes inside.
  4. "worse" and "talk" lines INSIDE: what really happens in there, step by step, each step bigger than the last, with
     kabir's funny panic in between.
  5. "climax" (exactly 1 line, inside): the moment the real reason is seen, loud and surprising.
  6. "twist" (1 or 2 lines, back outside, {third} says one): a funny or surprising flip. Not a lesson.
  7. "end" (exactly the last line, kabir, at most 9 words): a short joke that leads back to the first line, so the
     video feels like a loop.
- inside: true for {INSIDE[0] + 1} or 5 lines in one unbroken block that ends with the climax; false for all other lines.
- The picture inside: a crowd of small living characters with faces. step says what they do during that line, and it must
  SHOW the science of that line, truthfully: {table(STEPS)}. Use at least 3 different steps. Outside lines: "wander".
- world: where they land: {table(WORLDS)}.
- hue: the colour of the walls there.
- crowd: who lives there: {table(CROWDS)}. crowd_name: at most 14 Roman capitals.
- rival: a second kind that works with or against the first one, or "none"; rival_name the same way, or "".
- emoji: exactly one emoji that shows this very thing. If none exists, what the mystery is about (steam, water, fire),
  never a similar other thing (a teapot is not an electric kettle). place: where the family stands.
- number_big and number_label: for at most 2 inside lines where a number from the sources surprises ("120°C" with
  "ITNA GARAM"); number_big at most 11 characters, number_label at most 24. Otherwise both "".
- voice: Devanagari, the way people really talk (Hinglish words written in Devanagari). No Latin letters, no digits:
  write numbers as words. text: exactly the same words in Roman letters, word for word, same punctuation.
- style: how the voice actor says it, 3 to 7 English words, big and playful, different from line to line.
- face: the speaker's face; others: everybody else's. act: the speaker's body; use the big ones often.
- to: who it is said to; "danger" means the thing itself.
- sticker: words for the thumbnail, not for the video: one or two loud Hinglish words in Roman capitals (at most 13
  letters) for 2 to 4 lines, the way people shout ("BAAP RE!", "TAKK!"), never an English label; else "".
- hook_top and hook_big: the one title on screen, big at the start and small at the top until the end. Roman capitals, no
  emoji, at most 16 and 15 letters ("PYAAZ KE" / "ANDAR KAUN HAI?"). Read together they are one clear sentence about the
  mystery itself that somebody understands without sound; never about a side joke.
- recap: exactly 3 steps of the true answer, cause to effect. zoya says them inside, right after the climax, while the
  picture shows it once more. voice (Devanagari) and text (Roman): 2 to 4 words each, the same words.
- One hero, one mystery, one feeling: every line is about what is happening to kabir because of it. No second topic.
- If the thing is not found at home (a train, a bridge, a plane), it stands in the hall as zoya's magic model and works like
  the real one; kabir is in trouble with it at once.
- title: 35 to 58 characters in Roman Hinglish plus ONE emoji at the end: the thing in the first words, then its ONE odd
  detail that people have noticed and never understood, as a question ("Train mein steering hi nahi, phir mudti kaise
  hai?"). The odd detail matters more than the thing. Do not use this example. No hashtags, no ALL CAPS words, no "shocking", "100%"; fully answered by the video.
- topic: one English sentence naming the real answer.
- ask_top and ask_big: the question to the viewers, shown in place of the title during the last line. About their own home or
  habit and this thing, with exactly two short answers that split people, joined by "YA". Everybody can answer it without
  knowing the science. Roman capitals, at most 20 and 20 letters ("PYAAZ KAATTE WAQT" / "ROTE HO YA NAHI?").
- description: 2 short lines in Roman Hinglish that make people curious, then the same question once more, ending with
  "Comment mein likho!". No links.
- tags: 6 to 10 search phrases people type, English and Hinglish.
- hashtags: exactly 3, CamelCase, about this topic. Never #Shorts, #Viral, the channel, or another creator's name.
Nobody hits, slaps or threatens anyone; taunts only.
Every fact, number and movement must come from the sources. The jokes and the shrinking are imagination, the science
never is. Never invent a number, a study or a danger, and never give health advice."""


def write(session, pack: list[dict], question: str, third: str, feedback: str = "", plan: str = "",
          trending: list[str] | None = None) -> dict:
    listed = "\n".join(f"- {title}" for title in trending or []) or "(none found today)"
    return {**tidy(brain.ask(session, f"""Write a 30 to 40 second animated 3D Short that answers this with real science:
"{question}"

Use only facts found in these sources:
{brain._pack_text(pack)}

{brain._strategy_block(plan)}
The Hindi science Shorts going viral right now, with views and length. Study what the top titles and openings share and
use that PATTERN, never the words:
<trending_titles>
{listed}
</trending_titles>
Search tags on them (reuse only the ones that are true for this video): {", ".join(trends.popular_tags()[:40]) or "(none)"}
{f'Fix this problem from the last attempt: {feedback}' if feedback else ''}

What makes Shorts reach millions, and what this one must have: a face in trouble in the very first second, one mystery
everybody knows from home, something never seen before (the inside of an everyday thing, with living characters), a
new event every two or three seconds, an answer that makes people say "kya!", and an end that runs into the start.

{_rules(third)}""", SCHEMA)), "third": third}


def revise(session, pack: list[dict], short: dict, issues: list[str]) -> dict:
    draft = {key: short[key] for key in SCHEMA["required"]}
    return {**tidy(brain.ask(session, f"""This animated 3D science Short is not ready to post yet. What must be fixed:
{chr(10).join('- ' + issue for issue in issues)}

Return the full corrected story. Keep the question, the facts and what already works; where a point calls something weak,
write a stronger line, not the same one with a word changed. Never add a fact that is not in the sources.

<draft>
{json.dumps(draft, ensure_ascii=False)}
</draft>

{brain._pack_text(pack)}

{_rules(short['third'])}""", SCHEMA)), "third": short["third"]}


# ---------- checks in plain code ----------
LATIN_OR_DIGIT = re.compile(r"[A-Za-z0-9]")
# family shouting is fun, hitting is not (the first trial, 25 Dec 2026, had a mother promising a slap)
HITTING = re.compile(r"\b(thappad|thapad|chaanta|chanta|pitai|pitunga|pitungi|pitega|maarungi|maarunga|chappal|danda|slap)\b",
                     re.IGNORECASE)
FINAL = ("blocked", "title reads", "somebody else's")  # these need a new story, the rest can be repaired


def revisable(issues: list[str]) -> bool:
    return bool(issues) and not any(issue.startswith(FINAL) for issue in issues)


def _caps(text: str, keep: str = "") -> str:
    return " ".join(re.sub(rf"[^A-Z0-9 !?.'°%+=\-{keep}]", "", text.upper()).split())


def tidy(story: dict) -> dict:
    """Small slips that need no new request."""
    lines = []
    for line in story["lines"]:
        line = {**line, "voice": " ".join(line["voice"].split()), "text": " ".join(line["text"].split())}
        sticker = _caps(line["sticker"])
        line["sticker"] = sticker if len(sticker) <= 16 else ""
        if not line["inside"] or not line["number_big"].strip():
            line["number_big"] = line["number_label"] = ""
        if line["to"] == line["who"]:
            line["to"] = "danger"
        lines.append(line)
    if story["rival"] == story["crowd"] or not story["rival_name"].strip():
        story = {**story, "rival": "none", "rival_name": ""}
    return {**story, "title": " ".join(story["title"].split()), "lines": lines,
            **{key: _caps(story[key]) for key in ("hook_top", "hook_big", "crowd_name", "rival_name", "ask_top", "ask_big")}}


def _spoken(where: str, voice: str, text: str, most: int) -> list[str]:
    issues, said, shown = [], voice.split(), text.split()
    if not 1 <= len(said) <= most:
        issues.append(f"{where}: at most {most - 2} words, got {len(said)}")
    if LATIN_OR_DIGIT.search(voice):
        issues.append(f"{where}: voice must be Devanagari only, numbers as words")
    if quality.DEVANAGARI.search(text):
        issues.append(f"{where}: text must be in Roman letters")
    if abs(len(said) - len(shown)) > 1:
        issues.append(f"{where}: voice has {len(said)} words but text has {len(shown)}; they must match")
    return issues


def problems(story: dict) -> list[str]:
    lines, issues, title = story["lines"], [], story["title"]
    if not LINES[0] <= len(lines) <= LINES[1]:
        return [f"needs {LINES[0] + 1} to {LINES[1] - 1} lines, got {len(lines)}"]
    count = sum(len(line["voice"].split()) for line in lines)
    if not WORDS[0] <= count <= WORDS[1]:
        issues.append(f"all lines together must have {WORDS[0] + 7} to {WORDS[1] - 8} words, got {count}")
    beats = [line["beat"] for line in lines]
    late = [BEATS.index(beat) for beat in beats if beat not in ("talk", "worse")]
    if (beats[0] != "hook" or beats[1] != "stop" or beats[-1] != "end" or late != sorted(late)
            or any(beats.count(beat) != 1 for beat in ("hook", "stop", "climax", "end")) or "twist" not in beats
            or "worse" not in beats or any(beat in ("talk", "worse") for beat in beats[beats.index("climax"):])):
        issues.append(f"beats must go hook, stop, talk and worse, climax, twist, end; got {', '.join(beats)}")
    inside = [spot for spot, line in enumerate(lines) if line["inside"]]
    if (not INSIDE[0] <= len(inside) <= INSIDE[1] or inside[-1] - inside[0] + 1 != len(inside) or inside[0] < 2
            or lines[inside[-1]]["beat"] != "climax"):
        issues.append(f"inside must be true for {INSIDE[0] + 1} or 5 lines in one block that ends with the climax line")
    elif inside[0] > 3:  # people left while the family still stood there talking (own numbers, 28 Dec 2026)
        issues.append("only one talk line outside before the jump: line 4 must already be inside")
    elif len({lines[spot]["step"] for spot in inside}) < 2:
        issues.append("inside lines need at least 3 different steps")
    if any(lines[spot]["who"] not in (HERO, SMART) for spot in inside):
        issues.append("only kabir and zoya may speak inside")
    if {line["who"] for line in lines} != {HERO, SMART, story["third"]}:
        issues.append(f"exactly these people must speak: kabir, zoya, {story['third']}")
    if lines[0]["who"] != HERO or lines[-1]["who"] != HERO:
        issues.append("the first and the last line belong to kabir")
    if "?" not in lines[0]["text"]:  # own numbers of 28 Dec 2026: about 70% stayed after a question, 40-52% after a statement
        issues.append("line 1 must be a question that ends with a question mark")
    for number, line in enumerate(lines, 1):
        issues += _spoken(f"line {number}", line["voice"], line["text"], 10 if number in (1, len(lines)) else 14)
        if len(line["number_big"]) > 12 or len(line["number_label"]) > 26:
            issues.append(f"line {number}: number_big at most 11 characters, number_label at most 24")
    if sum(bool(line["number_big"]) for line in lines) > 2:
        issues.append("use at most 2 numbers")
    if len(story["recap"]) != 3:
        issues.append("recap needs exactly 3 steps")
    for number, step in enumerate(story["recap"], 1):
        issues += _spoken(f"recap {number}", step["voice"], step["text"], 6)
    for key, most in (("hook_top", 19), ("hook_big", 18), ("crowd_name", 17)):
        if not 2 <= len(story[key]) <= most:
            issues.append(f"{key} must be 2 to {most - 3} letters")
    for key in ("ask_top", "ask_big"):
        if not 3 <= len(story[key]) <= 24:
            issues.append(f"{key} must be 3 to 20 letters")
    if " YA " not in f" {story['ask_big']} " or not story["ask_big"].endswith("?"):
        issues.append("ask_big must offer two short answers joined by YA and end with a question mark")
    if len(story["rival_name"]) > 17:
        issues.append("rival_name must be at most 14 letters")
    icon = story["emoji"].strip()
    if not icon or len(icon) > 8 or re.search(r"[\w ]", icon):
        issues.append(f"emoji must be exactly one emoji, got {icon!r}")
    if not 20 <= len(title) <= 70:
        issues.append(f"the title must be 35 to 58 characters, got {len(title)}")
    if quality.CLICKBAIT.search(title) or "#" in title:
        issues.append("title reads as clickbait or has a hashtag")
    shown = " ".join([story["topic"], title, story["description"], *(story[key] for key in (
        "hook_top", "hook_big", "crowd_name", "rival_name", "ask_top", "ask_big")),
        *(f"{line['text']} {line['sticker']} {line['number_label']}" for line in lines),
        *(step["text"] for step in story["recap"])])
    for pattern, label in ((quality.BLOCKED_TOPICS, "blocked topic word"),
                           (trends.NOT_OURS, "somebody else's character or show")):
        found = pattern.search(shown)
        if found:
            issues.append(f"{label}: {found.group(0)}")
    hitting = HITTING.search(shown)
    if hitting:
        issues.append(f"nobody hits or threatens to hit anyone: replace '{hitting.group(0)}' with a funny taunt")
    return issues


def _solved(lines: list[dict]) -> int:
    """Where the three steps of the answer go: right after the climax, still inside. The video then ends on the joke;
    viewers leave as soon as somebody starts to sum up."""
    return [line["beat"] for line in lines].index("climax") + 1


def view(story: dict) -> dict:
    """The story in the shape the fact-checker and the viral judge read: everything that is said AND shown."""
    first = {"on screen": [story["hook_top"], story["hook_big"]],
             "characters there": [name for name in (story["crowd_name"], story["rival_name"]) if name]}
    scenes = []
    for line in story["lines"]:
        card = {}
        if line["inside"]:
            card["the characters there"] = STEPS[line["step"]]
            if line["number_big"]:
                card["number"] = f"{line['number_big']} {line['number_label']}"
        scenes.append({"speaker": line["who"], "caption": line["text"], "card": card})
    scenes[0]["card"] = first
    recap = [{"speaker": SMART, "caption": step["text"], "card": {}} for step in story["recap"]]
    solved = _solved(story["lines"])
    return {"title": story["title"], "thumbnail_text": f"{story['hook_top']} {story['hook_big']}",
            "scenes": [*scenes[:solved], *recap, *scenes[solved:]]}


# ---------- the finished file for the studio ----------
def finish(story: dict, rng: random.Random) -> dict:
    lines = []
    for row in story["lines"]:
        line = {key: row[key] for key in ("beat", "who", "voice", "text", "style", "face", "act", "to", "others")}
        if row["sticker"]:
            line["sticker"] = row["sticker"]
        if row["inside"]:
            line |= {"show": "inside", "step": row["step"]}
            if row["number_big"]:
                line["number"] = {"big": row["number_big"].strip(), "label": row["number_label"].strip().upper()}
        lines.append(line)
    lines[-1]["to"] = "viewer"
    solved = _solved(lines)
    voice, text = rng.choice(REMEMBER)
    recap = []
    for step in story["recap"]:
        recap.append({"word": len(text.split())})
        said, shown = (part.strip(" .!?।") for part in (step["voice"], step["text"]))
        voice, text = f"{voice} {said}!", f"{text} {shown}!"
    lines.insert(solved, {"beat": "recap", "who": SMART, "voice": voice, "text": text, "face": "firm", "act": "point",
                          "to": "viewer", "others": "happy", "style": "warm, clear, brisk, to the viewer",
                          "show": "inside", "step": lines[solved - 1]["step"]})
    cast = [HERO, SMART, story["third"]]
    return {
        **{key: value for key, value in story.items() if key not in SCHEMA["required"]},
        "kind": f"lens-{story['place']}", "show": "inside", "title": story["title"],
        "hook": [story["hook_top"], story["hook_big"]], "ask": [story["ask_top"], story["ask_big"]],
        "inside": {"emoji": story["emoji"].strip(), "world": story["world"], "hue": story["hue"],
                   "crowd": story["crowd"], "crowd_name": story["crowd_name"], "rival": story["rival"],
                   "rival_name": story["rival_name"]},
        "recap": recap, "cast": cast, "voices": {name: VOICES[name] for name in cast}, "seconds": list(SECONDS),
        "lines": [{"id": number, **line} for number, line in enumerate(lines, 1)],
        "topic": story["topic"], "description": story["description"], "tags": story["tags"],
        "hashtags": story["hashtags"],
    }


# ---------- the two jobs ----------
def make(work: Path, trial: bool) -> None:
    import requests

    from . import run, strategy
    from . import youtube as youtube_api

    moment, entries = history.now(), history.load()
    session = requests.Session()
    session.headers["User-Agent"] = run.USER_AGENT
    youtube = youtube_api.service()
    youtube_api.check_channel(youtube)
    plan = strategy.load() if trial else strategy.review_if_due(session, youtube, entries, moment)
    story = finish(run.create_story_short(session, youtube, entries, plan, three_d=True), random.SystemRandom())
    work.mkdir(parents=True, exist_ok=True)
    (work / "daily.json").write_text(json.dumps(story, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Story: {story['title']}")
    print("\n".join(f"  {line['who']}: {line['text']}" for line in story["lines"]))


def check_words(snippet: dict) -> None:
    """The last look at exactly what YouTube will get (the pictures and the sound were checked by the studio)."""
    text = " ".join([snippet["title"], snippet["description"], *snippet["tags"]])
    borrowed = trends.NOT_OURS.search(text)
    stop = [f"somebody else's show or character: {borrowed.group(0)}"] if borrowed else []
    if quality.CLICKBAIT.search(snippet["title"]):
        stop.append("the title reads as clickbait")
    if re.search(r"[<>]", snippet["title"] + snippet["description"]):
        stop.append("< or > in the title or description (YouTube refuses them)")
    print(f"Title: {snippet['title']}\nSearch tags: {', '.join(snippet['tags'])}")
    if stop:
        raise RuntimeError("Not uploaded: " + "; ".join(stop))


def send(work: Path, video: Path, thumb: Path) -> None:
    from . import youtube as youtube_api

    story, moment, entries = json.loads((work / "daily.json").read_text(encoding="utf-8")), history.now(), history.load()
    allowed, reason = history.can_upload(entries, moment)
    if not allowed:  # another run was faster
        print(f"Not uploaded: {reason}")
        return
    if not video.is_file():
        raise RuntimeError("The checked video is missing")
    youtube = youtube_api.service()
    youtube_api.check_channel(youtube)
    publish_at = youtube_api.go_live_time(history.now(), history.public_times(entries))
    check_words(youtube_api.build_body(story, publish_at)["snippet"])
    video_id = youtube_api.upload(youtube, story, video, publish_at)
    history.record(entries, moment, story, video_id, public=publish_at)
    print(f"Uploaded: https://www.youtube.com/shorts/{video_id}"
          + (f" (private until it goes public at {publish_at:%d %b %I:%M %p} India time)" if publish_at else ""))
    youtube_api.set_thumbnail(youtube, video_id, thumb)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Write or upload one 3D science Short")
    steps = parser.add_subparsers(dest="step", required=True)
    one = steps.add_parser("write")
    one.add_argument("work", type=Path)
    one.add_argument("--trial", action="store_true")
    two = steps.add_parser("send")
    for name in ("work", "video", "thumb"):
        two.add_argument(name, type=Path)
    args = parser.parse_args(argv)
    if args.step == "write":
        make(args.work, args.trial)
    else:
        send(args.work, args.video, args.thumb)
    return 0


if __name__ == "__main__":
    sys.exit(main())
