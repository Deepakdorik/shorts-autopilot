"""Makes and uploads one Short. Anything that fails a check is never published."""
import argparse
import json
import sys
from pathlib import Path

from . import config, history, quality, render, voice
from .strategy import plan_text as strategy_plan

USER_AGENT = "ShortsAutopilot/1.0"


def create_short(session, youtube, entries: list[dict], strategy: dict | None = None) -> dict:
    from . import brain, sources, trends

    strategy = strategy or {}
    plan = strategy_plan(strategy)
    format_name = history.next_format(entries, strategy)
    trending = trends.popular_titles(youtube)
    news = sources.headlines(session)
    # Drop news stories that an earlier Short already used
    news = [item for item in news if not history.repeat_problem(entries, "", item.get("url", ""))]
    if not news:
        raise RuntimeError("No new science news could be read")
    past_topics = [f"{entry['topic']} ({entry.get('title', '')})" for entry in entries]
    print(f"Format: {format_name}; {len(trending)} popular titles, {len(news)} new science stories"
          + ("; following this week's strategy" if plan else ""))

    feedback = ""
    for attempt in range(1, config.MAX_ATTEMPTS + 1):
        print(f"Attempt {attempt}: choosing and writing")
        try:
            pick = brain.pick_topic(session, news, trending, past_topics, format_name, feedback, plan)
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

            short = brain.write_short(session, pack, format_name, feedback, plan)
            short["news_url"] = headline.get("url", "")
            issues = quality.problems(short)
            repeat = history.repeat_problem(entries, short["title"])
            if repeat:
                issues.append(f"title {repeat}")
            if issues:
                feedback = "; ".join(issues)
                print(f"Rejected by quality check: {feedback}")
                continue

            verdict = brain.fact_check(session, short, pack)
        except brain.BadAnswer as error:
            feedback = f"The last answer was unusable: {error}"
            print(f"Rejected: {feedback}")
            continue

        print(f"Fact-check: {'approved' if verdict['approved'] else 'not approved'}, "
              f"{len(verdict['problems'])} problems, {len(verdict['supporting_urls'])} matching sources")
        if verdict["approved"] and len(verdict["supporting_urls"]) >= 2:
            short["format"] = format_name
            short["sources"] = verdict["supporting_urls"]
            return short
        feedback = "; ".join(verdict["problems"]) or "Not enough sources support the script."
        print(f"Rejected by fact-check: {feedback}")
    raise RuntimeError(f"No Short passed the checks after {config.MAX_ATTEMPTS} attempts")


# Problems a second pass over the same draft can fix. Blocked topics and clickbait titles are never "fixed".
STORY_FIXABLE = ("needs 7 to 10", "title must be", "the last scene must be", "scene ", "voice script should be",
                 "use at most", "cast must be", "the characters", "thumbnail_text must")
STORY_REVISIONS = 2
# A draft with at most this many claims the sources do not support gets them taken out once and is fact-checked again.
# On 25 Dec 2026 one exaggerated line threw a good story away, and that slot stayed empty.
FACT_FIXES = 3


def supported(verdict: dict) -> bool:
    return bool(verdict["approved"]) and len(verdict["supporting_urls"]) >= 2


def story_revisable(issues: list[str]) -> bool:
    return bool(issues) and all(issue.startswith(STORY_FIXABLE) for issue in issues)


def create_story_short(session, youtube, entries: list[dict], strategy: dict | None = None,
                       three_d: bool = False) -> dict:
    """A real "kyun / kaise" answer told as a cartoon story. Same safety as every Short: facts only from the
    sources, the plain-code checks, and the independent fact-check. three_d: the 3D studio's stories (science3d.py),
    the daily style since 25 Dec 2026."""
    import random

    from . import brain, science3d, sources, trends
    from .toon import cast as casting

    revise, check, revisable, view = (
        (science3d.revise, science3d.problems, science3d.revisable, science3d.view) if three_d else
        (brain.revise_story_short, quality.problems, story_revisable, dict))

    strategy = strategy or {}
    plan = strategy_plan(strategy)
    trending = trends.popular_titles(youtube)
    viral_tags = trends.matching_hashtags(config.TRUE_HASHTAGS)
    print(f"{len(trending)} viral titles now: " + (" | ".join(trending[:5]) or "(nothing found)"))
    print("Viral hashtags for this Short: " + (" ".join(viral_tags) or "(none)"))
    past_topics = [f"{entry['topic']} ({entry.get('title', '')})" for entry in entries]
    feedback = ""
    repair = None  # (draft, its sources, its cast and series, fixes): the next attempt improves a draft that came close
    tried = []  # this run's own questions: on 24 Dec 2026 all 3 attempts asked about the same street light
    best, best_score = None, 0.0  # the best fact-checked Short, in case none reaches the viral bar
    close = None  # the best draft again, with what to fix: improved further when every attempt is used up
    for attempt in range(1, config.MAX_ATTEMPTS + config.EXTRA_REPAIRS + 1):
        if attempt > config.MAX_ATTEMPTS:
            if not close or best_score >= config.VIRAL_FALLBACK_AVERAGE:
                break
            repair = close
        try:
            if repair:
                print(f"Attempt {attempt}: improving the last draft")
                draft, pack, extra, fixes = repair
                short = revise(session, pack, draft, fixes)
                repair = None
            else:
                print(f"Attempt {attempt}: choosing the question")
                pick = brain.pick_question(session, trending, past_topics + tried, feedback, plan)
                tried.append(f"{pick['topic']} ({pick['question']})")
                repeat = (history.repeat_problem(entries, pick["topic"])
                          or history.repeat_problem(entries, pick["question"]))
                if repeat:
                    feedback = f"Question rejected because {repeat}. Choose a completely different subject."
                    print(f"Rejected as a repeat: {feedback}")
                    continue
                pack = sources.wiki_pack(session, pick["wikipedia_terms"])
                if len(pack) < 2:
                    feedback = f"Not enough source material for: {pick['question']}. Choose another question."
                    print(f"Rejected: {feedback}")
                    continue
                print(f"Question: {pick['question']} ({len(pack)} sources)")
                extra = dict(style="story", pillar="why", viral_hashtags=viral_tags,
                             episode=1 + sum(1 for entry in entries if entry.get("style") in ("story", "3d")))
                if three_d:
                    extra["style"] = "3d"
                    short = science3d.write(session, pack, pick["question"], science3d.third_person(entries), feedback,
                                            plan, trending)
                else:
                    extra["cast_seed"] = random.SystemRandom().randrange(1, 2**31)
                    cast = casting.generate(extra["cast_seed"], "why")
                    short = brain.write_story_short(session, pack, pick["question"], cast, feedback, plan, trending)
            short.update(extra)
            issues = check(short)
            for revision in range(1, STORY_REVISIONS + 1):
                if not revisable(issues):
                    break
                print(f"Fixing the draft ({revision}): {'; '.join(issues)}")
                short = {**revise(session, pack, short, issues), **extra}
                issues = check(short)
            repeat = history.repeat_problem(entries, short["title"])
            if repeat:
                issues.append(f"title {repeat}")
            if issues:
                feedback = "; ".join(issues)
                print(f"Rejected by quality check: {feedback}")
                continue
            verdict = brain.fact_check(session, view(short), pack)
            if not supported(verdict) and 0 < len(verdict["problems"]) <= FACT_FIXES:
                print(f"Taking out what the sources do not support: {'; '.join(verdict['problems'])}")
                fixed = {**revise(session, pack, short, [
                    "The sources do not support this. Take the claim out, or say only what the sources say: " + problem
                    for problem in verdict["problems"]]), **extra}
                if not check(fixed) and not history.repeat_problem(entries, fixed["title"]):
                    short, verdict = fixed, brain.fact_check(session, view(fixed), pack)
        except brain.BadAnswer as error:
            feedback = f"The last answer was unusable: {error}"
            print(f"Rejected: {feedback}")
            continue
        print(f"Fact-check: {'approved' if verdict['approved'] else 'not approved'}, "
              f"{len(verdict['problems'])} problems, {len(verdict['supporting_urls'])} matching sources")
        if not supported(verdict):
            feedback = "; ".join(verdict["problems"]) or "Not enough sources support the script."
            print(f"Rejected by fact-check: {feedback}")
            continue
        short["format"] = "story"
        short["sources"] = verdict["supporting_urls"]
        try:
            viral = brain.viral_check(session, view(short))
        except brain.BadAnswer as error:
            print(f"Viral QC answer unusable ({error}); keeping the fact-check's approval only")
            viral = {"average": config.VIRAL_FALLBACK_AVERAGE, "lowest": 0, "fixes": []}
        print(f"Viral QC: average {viral['average']} "
              f"({', '.join(f'{f} {viral[f]}' for f in brain.VIRAL_FIELDS if f in viral)})")
        if brain.viral_passes(viral):
            return short
        if viral["average"] > best_score:
            best, best_score = short, viral["average"]
            if best_score >= config.VIRAL_REPAIR_AVERAGE and viral.get("fixes"):
                repair = close = short, pack, extra, viral["fixes"]  # no gain from it: then a new question
        feedback = ("A top Hindi curiosity creator says this would not go viral yet. Pick a question with more mass "
                    "curiosity or rewrite with these fixes: "
                    + "; ".join(viral.get("fixes") or ["make the hook, surprise and ending much stronger"]))
        print(f"Rejected by viral QC: {feedback}")
    if best is not None and best_score >= config.VIRAL_FALLBACK_AVERAGE:
        print(f"No attempt reached the viral bar; posting the best one (viral {best_score}): {best['title']}")
        return best
    raise RuntimeError(f"No story Short passed the checks after {config.MAX_ATTEMPTS} attempts")


def render_short(short: dict, clips, video_path: Path) -> float:
    if short.get("style") == "story":
        from .toon import render as toon_render

        return toon_render.render(short, clips, video_path)
    return render.render(short, clips, video_path)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Make and upload one Short")
    parser.add_argument("--fixture", type=Path, help="render this saved script instead of calling Gemini")
    parser.add_argument("--no-upload", action="store_true", help="make the video but do not publish it")
    args = parser.parse_args(argv)
    if args.fixture:
        args.no_upload = True  # A saved test script must never reach the channel

    moment = history.now()
    entries = history.load()
    if not args.no_upload:
        allowed, reason = history.can_upload(entries, moment)
        if not allowed:
            print(f"Nothing to do: {reason}")
            return 0

    youtube = None
    if args.fixture:
        short = json.loads(args.fixture.read_text(encoding="utf-8"))
        issues = quality.problems(short)
        if issues:
            print("Fixture failed checks: " + "; ".join(issues))
            return 1
    else:
        import requests

        from . import youtube as youtube_api

        session = requests.Session()
        session.headers["User-Agent"] = USER_AGENT
        youtube = youtube_api.service()
        youtube_api.check_channel(youtube)
        from . import strategy as weekly

        make = create_story_short if config.SHORT_STYLE == "story" else create_short
        short = make(session, youtube, entries, weekly.review_if_due(session, youtube, entries, moment))

    stamp = moment.strftime("%Y%m%d-%H%M")
    video_path = config.OUTPUT_DIR / f"short-{stamp}.mp4"
    clips = voice.synthesize(short)
    seconds = render_short(short, clips, video_path)
    (video_path.with_suffix(".json")).write_text(json.dumps(short, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rendered {video_path} ({seconds:.1f}s): {short['title']}")
    thumb_path = None
    if short.get("style") == "story":
        try:
            from .toon import story_thumb

            thumb_path = story_thumb.make(short, video_path.with_name(video_path.stem + "-thumb.jpg"))
            print(f"Thumbnail made: {thumb_path} ({story_thumb.hook_text(short)})")
        except Exception as error:  # noqa: BLE001  a thumbnail problem never stops the video
            thumb_path = None
            print(f"Thumbnail skipped: {error}")

    if args.no_upload:
        return 0

    from . import youtube as youtube_api

    youtube = youtube or youtube_api.service()
    publish_at = youtube_api.go_live_time(history.now(), history.public_times(entries))
    video_id = youtube_api.upload(youtube, short, video_path, publish_at)
    history.record(entries, moment, short, video_id, public=publish_at)
    print(f"Uploaded: https://www.youtube.com/shorts/{video_id}"
          + (f" (private until it goes public at {publish_at:%d %b %I:%M %p} India time)" if publish_at else ""))
    if thumb_path:
        youtube_api.set_thumbnail(youtube, video_id, thumb_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
