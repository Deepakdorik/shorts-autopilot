"""Tests the whole flow with fake services: nothing is uploaded and no API is called."""
import base64
import io
import json
import os
import ssl
import tempfile
import unittest
import wave
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import HttpMockSequence

from autopilot import brain, config, errors, history, quality, run, sources, voice, youtube

SAMPLE = json.loads((config.ROOT / "fixtures" / "sample.json").read_text(encoding="utf-8"))
MORNING = datetime(2026, 11, 23, 9, 17, tzinfo=config.TIMEZONE)
EVENING = datetime(2026, 11, 23, 19, 17, tzinfo=config.TIMEZONE)
NEWS = [{"title": "Neutron star study", "url": "https://news.test/a", "summary": "A study."}]
PACK = [
    {"title": "Study", "url": "https://news.test/a", "text": "fact " * 100},
    {"title": "Neutron star", "url": "https://en.wikipedia.org/wiki/Neutron_star", "text": "fact " * 100},
]
GOOD = {"approved": True, "problems": [], "supporting_urls": [p["url"] for p in PACK] + ["https://invented.test/x"]}
BAD = {"approved": False, "problems": ["number is wrong"], "supporting_urls": []}
FOUND = json.dumps({"items": [{"id": {"videoId": "viral1"}}]})  # what each viral search finds
CHART = json.dumps({"items": [{
    "id": "viral1",
    "snippet": {"title": "Toilet ka pipe muda hua kyun hota hai? #science", "channelId": "c1",
                "defaultAudioLanguage": "hi"},
    "contentDetails": {"duration": "PT45S"},
    "statistics": {"viewCount": "236000"},
}]})


def script() -> dict:
    return {key: SAMPLE[key] for key in ("topic", "title", "description", "tags", "hashtags", "scenes")}


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload, self.status_code = payload, status_code

    def json(self):
        return self.payload


def text_response(answer) -> FakeResponse:
    return FakeResponse({"steps": [{"type": "model_output", "content": [
        {"type": "text", "text": json.dumps(answer, ensure_ascii=False)}]}]})


class FakeGemini:
    def __init__(self, verdicts, first_status=None):
        self.verdicts = list(verdicts)
        self.first_status = first_status
        self.requests = []

    def post(self, url, headers, json, timeout):
        self.requests.append((url, headers, json))
        if self.first_status:
            status, self.first_status = self.first_status, None
            return FakeResponse({}, status)
        properties = json["response_format"]["schema"]["properties"]
        if "headline_index" in properties:
            return text_response({"headline_index": 0, "topic": SAMPLE["topic"], "wikipedia_terms": ["Neutron star"]})
        if "scenes" in properties:
            return text_response(script())
        return text_response(self.verdicts.pop(0))


class Line(HttpMockSequence):
    """YouTube's answers in order. An error in the list is a dropped line: as in the real library, nothing gets through
    after it until the line is closed and opened again."""
    broken = None

    def request(self, *args, **kwargs):
        if not self.broken and isinstance(self._iterable[0], Exception):
            self.broken = self._iterable.pop(0)
        if self.broken:
            raise self.broken
        return super().request(*args, **kwargs)

    def close(self):
        self.broken = None


def fake_youtube(responses):
    return build("youtube", "v3", developerKey="test", http=Line(responses), static_discovery=True)


class Rules(unittest.TestCase):
    def test_sample_passes(self):
        self.assertEqual(quality.problems(SAMPLE), [])

    def test_blocked_topic_is_rejected(self):
        short = script()
        short["title"] = "Yeh diet aapka cancer theek karegi"
        self.assertTrue(any("blocked" in issue for issue in quality.problems(short)))

    def test_one_upload_per_slot_and_two_per_day(self):
        entries = [{"date": "2026-11-23", "slot": "morning", "format": "what_if"}]
        self.assertFalse(history.can_upload(entries, MORNING)[0])
        self.assertTrue(history.can_upload(entries, EVENING)[0])
        entries.append({"date": "2026-11-23", "slot": "evening", "format": "discovery"})
        self.assertFalse(history.can_upload(entries, EVENING)[0])

    def test_formats_rotate(self):
        entries = [{"format": name} for name in config.FORMATS]
        self.assertEqual(history.next_format(entries), next(iter(config.FORMATS)))

    def test_strategy_favours_winners_but_keeps_variety(self):
        entries = [{"format": name} for name in config.FORMATS if name != "size_shock"] + [{"format": "size_shock"}]
        entries += [{"format": "what_if"}, {"format": "discovery"}]
        plan = {"favour_formats": ["size_shock"], "avoid_formats": ["countdown"]}
        self.assertEqual(history.next_format(entries, plan), "size_shock")
        entries.append({"format": "size_shock"})
        self.assertNotEqual(history.next_format(entries, plan), "size_shock")  # never twice in a row
        recent_countdown = entries + [{"format": "countdown"}]
        for _ in range(4):
            recent_countdown.append({"format": history.next_format(recent_countdown, plan)})
        self.assertEqual([e["format"] for e in recent_countdown[-4:]].count("countdown"), 0)

    def test_repeated_topic_title_or_story_is_rejected(self):
        entries = [{"topic": "Atom Sized Primordial Black Hole Destroying Stars",
                    "title": "Atom jitna chota black hole poore taare ko kaise phaad sakta hai?",
                    "sources": ["https://news.test/a"], "news_url": "https://news.test/a"}]
        self.assertTrue(history.repeat_problem(entries, "Primordial black holes destroying stars"))
        self.assertTrue(history.repeat_problem(entries, "Chota black hole taare kaise phaad sakta?"))
        self.assertTrue(history.repeat_problem(entries, "", "https://news.test/a"))
        self.assertEqual(history.repeat_problem(entries, "Why the Moon has no air", "https://news.test/b"), "")

    def test_title_rules(self):
        short = script()
        short["title"] = "Shocking black hole fact"
        self.assertTrue(any("clickbait" in issue for issue in quality.problems(short)))
        short["title"] = "Neutron star ka wajan #Shorts"
        self.assertTrue(any("hashtags" in issue for issue in quality.problems(short)))
        short["title"] = "Neutron star " * 7
        self.assertTrue(any("characters" in issue for issue in quality.problems(short)))

    def test_fixture_is_never_uploaded(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(config, "OUTPUT_DIR", Path(folder)), \
                mock.patch.object(config, "TTS_PROVIDER", "dry"), \
                mock.patch.object(run.render, "render", lambda *_: 37.0), \
                mock.patch.object(youtube, "upload", side_effect=AssertionError("fixture reached upload")):
            self.assertEqual(run.main(["--fixture", str(config.ROOT / "fixtures" / "sample.json")]), 0)


@mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"})
@mock.patch.object(sources, "headlines", lambda _session: NEWS)
@mock.patch.object(sources, "build_pack", lambda *_: PACK)
class Flow(unittest.TestCase):
    def chart(self):
        return fake_youtube([({"status": "200"}, FOUND)] * len(config.TREND_QUERIES) + [({"status": "200"}, CHART)])

    def test_short_passes_after_fact_check_retry(self):
        fake = FakeGemini([BAD, GOOD])
        short = run.create_short(fake, self.chart(), [])
        self.assertEqual(short["sources"], [p["url"] for p in PACK])  # invented URL removed
        self.assertIn("Toilet ka pipe muda hua kyun hota hai? (236K views, 45 s)", fake.requests[0][2]["input"])
        retry_prompt = fake.requests[3][2]["input"]
        self.assertIn("number is wrong", retry_prompt)
        for url, headers, body in fake.requests:
            self.assertTrue(url.endswith("/v1beta/interactions"))
            self.assertEqual(headers["x-goog-api-key"], "test-key")
            self.assertNotIn("key=", url)
            self.assertNotIn("tools", body)  # Search grounding is not free

    def test_loosely_written_source_links_still_count(self):
        loose = {"approved": True, "problems": [],
                 "supporting_urls": ["http://NEWS.test/a/", "https://www.en.wikipedia.org/wiki/Neutron%5Fstar"]}
        short = run.create_short(FakeGemini([loose]), self.chart(), [])
        self.assertEqual(short["sources"], [p["url"] for p in PACK])

    def test_approved_script_without_listed_links_uses_its_source_pack(self):
        bare = {"approved": True, "problems": [], "supporting_urls": []}
        short = run.create_short(FakeGemini([bare]), self.chart(), [])
        self.assertEqual(short["sources"], [p["url"] for p in PACK])

    def test_used_news_story_is_never_reused(self):
        entries = [{"topic": "Old", "title": "Old title", "format": "what_if", "sources": [],
                    "news_url": NEWS[0]["url"]}]
        with self.assertRaisesRegex(RuntimeError, "No new science news"):
            run.create_short(FakeGemini([GOOD]), self.chart(), entries)

    def test_weekly_plan_reaches_the_prompts(self):
        fake = FakeGemini([GOOD])
        run.create_short(fake, self.chart(), [], {"plan": "Lean into space size comparisons"})
        self.assertIn("Lean into space size comparisons", fake.requests[0][2]["input"])
        self.assertIn("Lean into space size comparisons", fake.requests[1][2]["input"])

    def test_next_free_model_used_on_quota_limit(self):
        fake = FakeGemini([GOOD], first_status=429)
        run.create_short(fake, self.chart(), [])
        self.assertEqual(fake.requests[0][2]["model"], config.TEXT_MODELS[0])
        self.assertEqual(fake.requests[1][2]["model"], config.TEXT_MODELS[1])

    def test_never_publishes_when_fact_check_keeps_failing(self):
        fake = FakeGemini([BAD] * config.MAX_ATTEMPTS)
        with self.assertRaises(RuntimeError):
            run.create_short(fake, self.chart(), [])

    def test_error_message_is_useful_and_hides_the_key(self):
        payload = {"error": {"status": "INVALID_ARGUMENT", "message": "Bad key test-key",
                             "details": [{"reason": "API_KEY_INVALID"}]}}
        message = errors.describe(FakeResponse(payload, 400))
        self.assertIn("API_KEY_INVALID", message)
        self.assertNotIn("test-key", message)

    def test_waits_and_retries_when_every_model_is_busy(self):
        replies = [FakeResponse({}, 503)] * len(config.TEXT_MODELS) + [FakeResponse({"ok": True})]
        calls = []

        def post(model):
            calls.append(model)
            return replies[len(calls) - 1]

        with mock.patch("autopilot.errors.time.sleep") as sleep:
            response = errors.call_models(post, config.TEXT_MODELS, "Gemini")
        self.assertEqual(response.json(), {"ok": True})
        sleep.assert_called_once_with(config.RETRY_WAITS[1])
        self.assertEqual(calls[-1], config.TEXT_MODELS[0])

    def test_gives_up_after_all_retries_and_skips_missing_models(self):
        calls = []

        def post(model):
            calls.append(model)
            return FakeResponse({}, 404 if model == "gone" else 503)

        with mock.patch("autopilot.errors.time.sleep"), self.assertRaises(RuntimeError):
            errors.call_models(post, ("gone", "busy"), "Gemini")
        self.assertEqual(calls.count("gone"), 1)
        self.assertEqual(calls.count("busy"), len(config.RETRY_WAITS))

    def test_error_message_handles_other_reply_shapes(self):
        new_style = errors.describe(FakeResponse({"error": {"code": "invalid_request", "message": "bad field"}}, 400))
        self.assertIn("invalid_request", new_style)
        self.assertIn("bad field", new_style)
        as_list = errors.describe(FakeResponse([{"error": {"message": "listed"}}], 400))
        self.assertIn("listed", as_list)
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}):
            unknown = errors.describe(FakeResponse({"oops": "test-key here"}, 400))
        self.assertIn("raw reply", unknown)
        self.assertNotIn("test-key", unknown)

    def test_busy_model_falls_back_to_generate_content(self):
        answer = {"approved": True, "problems": [], "supporting_urls": []}
        classic = FakeResponse({"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}]})
        session = mock.Mock()
        session.post.side_effect = [FakeResponse({}, 503), classic]
        self.assertEqual(brain.ask(session, "check", brain.VERDICT_SCHEMA), answer)
        fallback_url = session.post.call_args_list[1].args[0]
        self.assertTrue(fallback_url.endswith(f"/models/{config.TEXT_MODELS[0]}:generateContent"))
        self.assertNotIn("key=", fallback_url)

    def test_failed_fallback_keeps_model_for_retry(self):
        session = mock.Mock()
        session.post.side_effect = [FakeResponse({}, 503), FakeResponse({}, 404)] * len(config.TEXT_MODELS) + [
            text_response(GOOD)]
        with mock.patch("autopilot.errors.time.sleep"):
            self.assertTrue(brain.ask(session, "check", brain.VERDICT_SCHEMA)["approved"])
        self.assertEqual(session.post.call_args_list[-1].kwargs["json"]["model"], config.TEXT_MODELS[0])

    def test_malformed_answer_is_rejected(self):
        with self.assertRaises(brain.BadAnswer):
            brain._matches({"approved": "yes", "problems": [], "supporting_urls": []}, brain.VERDICT_SCHEMA)


class Voice(unittest.TestCase):
    def test_gemini_wav_is_decoded_and_split(self):
        rate = config.TTS_SAMPLE_RATE
        tone = (np.sin(np.arange(rate * 3) / 8) * 12000).astype(np.int16)
        gap = np.zeros(rate // 3, dtype=np.int16)
        pcm = np.concatenate([tone, gap, tone, gap, tone])  # two scenes, then the thank-you line
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(rate)
            output.writeframes(pcm.tobytes())
        payload = {"steps": [{"type": "model_output", "content": [
            {"type": "audio", "data": base64.b64encode(buffer.getvalue()).decode()}]}]}
        short = {"scenes": [{"voice_text": "क" * 10, "caption": "a"}, {"voice_text": "ख" * 10, "caption": "b"}]}
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), \
                mock.patch.object(config, "TTS_PROVIDER", "gemini"), \
                mock.patch.object(config, "OUTRO_VOICE", "ग" * 10), \
                mock.patch.object(voice.requests, "post", return_value=FakeResponse(payload)):
            clips = voice.synthesize(short)
        self.assertEqual(len(clips), 3)  # one per scene, then the spoken thank-you
        self.assertEqual(sum(len(clip) for clip in clips), len(pcm))
        self.assertLess(abs(len(clips[0]) - (rate * 3 + rate // 6)), rate // 5)


class Upload(unittest.TestCase):
    def test_only_the_configured_channel_is_allowed(self):
        right = json.dumps({"items": [{"snippet": {"customUrl": config.CHANNEL_HANDLE}}]})
        wrong = json.dumps({"items": [{"snippet": {"customUrl": "@bgminews7424"}}]})
        youtube.check_channel(fake_youtube([({"status": "200"}, right)]))
        with self.assertRaises(RuntimeError):
            youtube.check_channel(fake_youtube([({"status": "200"}, wrong)]))

    def test_late_runs_are_scheduled_for_a_good_time(self):
        at = lambda day, hour, minute=0: datetime(2026, 12, day, hour, minute, tzinfo=config.TIMEZONE)  # noqa: E731
        with mock.patch.object(config, "PRIVACY_STATUS", "public"):
            self.assertIsNone(youtube.go_live_time(at(7, 12, 17)))  # on time: public now
            self.assertIsNone(youtube.go_live_time(at(7, 21, 17)))
            self.assertEqual(youtube.go_live_time(at(7, 3, 10)), at(7, 12))  # a 3 AM run waits for noon
            self.assertEqual(youtube.go_live_time(at(7, 15, 40)), at(7, 20))
            self.assertEqual(youtube.go_live_time(at(7, 23, 30)), at(8, 12))  # after the last window: next noon
            self.assertIsNone(youtube.go_live_time(at(7, 19, 50)))  # 10 minutes away: just go live now
            self.assertEqual(youtube.go_live_time(at(8, 1), [at(8, 12)]), at(8, 13))  # noon is taken: an hour later
            for hour in range(24):  # whatever GitHub does: never at night, and never two at once
                public = youtube.go_live_time(at(8, hour, 25), [at(8, 20)]) or at(8, hour, 25)
                self.assertTrue(12 <= public.hour < 15 or 20 <= public.hour < 23)
                self.assertGreaterEqual(abs(public - at(8, 20)), config.LIVE_GAP)
        with mock.patch.object(config, "PRIVACY_STATUS", "private"):
            self.assertIsNone(youtube.go_live_time(at(7, 3, 10)))  # test uploads are never scheduled public
        short = {**SAMPLE, "sources": [p["url"] for p in PACK]}
        status = youtube.build_body(short, at(7, 9))["status"]
        self.assertEqual((status["privacyStatus"], status["publishAt"]), ("private", "2026-12-07T03:30:00Z"))
        self.assertNotIn("publishAt", youtube.build_body(short)["status"])

    def test_upload_sends_correct_metadata(self):
        short = {**SAMPLE, "sources": [p["url"] for p in PACK]}
        body = youtube.build_body(short)
        self.assertFalse(body["status"]["selfDeclaredMadeForKids"])
        self.assertIn(PACK[0]["url"], body["snippet"]["description"])
        self.assertIn("AI tools", body["snippet"]["description"])
        self.assertTrue(body["snippet"]["description"].startswith("#NeutronStar #SpaceFacts #Shorts"))
        self.assertIn("NeutronStar", body["snippet"]["tags"])
        service = fake_youtube([
            ({"status": "200", "location": "http://upload.test/resume"}, ""),
            ({"status": "200"}, json.dumps({"id": "abc123"})),
        ])
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "test.mp4"
            video.write_bytes(b"0" * 2048)
            self.assertEqual(youtube.upload(service, short, video), "abc123")

    def test_a_dropped_line_does_not_lose_the_finished_video(self):
        drop = ssl.SSLEOFError(8, "EOF occurred in violation of protocol")
        start = ({"status": "200", "location": "http://upload.test/resume"}, "")
        done = ({"status": "200"}, json.dumps({"id": "abc123"}))

        def send(*answers):
            line = list(answers)
            with mock.patch.object(youtube.time, "sleep"), tempfile.TemporaryDirectory() as folder:
                video = Path(folder) / "test.mp4"
                video.write_bytes(b"0" * 2048)
                video_id = youtube.upload(fake_youtube(line), {**SAMPLE, "sources": []}, video)
            self.assertEqual((video_id, line), ("abc123", []))

        send(drop, start, done)  # YouTube had closed the line while the video was being made
        send(start, drop, ({"status": "308"}, ""), done)  # cut halfway: the rest goes on a new line
        send(start, drop, done)  # cut after the last byte: YouTube has the video, so nothing is sent again
        with self.assertRaises(ssl.SSLEOFError):
            send(*[drop] * 6)  # no way through: give up after a minute
        with self.assertRaises(HttpError):
            send(({"status": "403"}, "{}"), start, done)  # YouTube says no: never insist


class WeeklyReview(unittest.TestCase):
    MOMENT = datetime(2026, 11, 25, 9, 17, tzinfo=config.TIMEZONE)
    ENTRIES = [
        {"date": f"2026-11-1{day}", "slot": "morning", "format": fmt, "topic": f"Topic {day}",
         "title": f"Title {day}", "video_id": f"vid{day}", "sources": []}
        for day, fmt in ((0, "size_shock"), (1, "what_if"), (2, "myth_buster"))
    ]
    STATS = json.dumps({"items": [
        {"id": f"vid{day}", "statistics": {"viewCount": str(views), "likeCount": "5", "commentCount": "1"}}
        for day, views in ((0, 900), (1, 40), (2, 120))
    ]})
    REVIEW = {"diagnosis": ["Size comparisons won"], "plan": "More size comparisons",
              "favour_formats": ["size_shock"], "avoid_formats": []}

    def run_review(self, strategy, service, review=None):
        entries = json.loads(json.dumps(self.ENTRIES))
        with tempfile.TemporaryDirectory() as folder:
            files = Path(folder) / "strategy.json", Path(folder) / "report.md"
            if strategy:
                files[0].write_text(json.dumps(strategy), encoding="utf-8")
            with mock.patch.object(config, "STRATEGY_FILE", files[0]), \
                    mock.patch.object(config, "REPORT_FILE", files[1]), \
                    mock.patch.object(history, "save") as save, \
                    mock.patch.object(brain, "ask", return_value=review or self.REVIEW) as ask:
                with mock.patch.object(run_strategy(), "load", lambda: strategy):
                    result = run_strategy().review_if_due(None, service, entries, self.MOMENT)
                report = files[1].read_text(encoding="utf-8") if files[1].exists() else ""
        return result, report, entries, ask, save

    def test_review_reads_views_and_sets_plan(self):
        result, report, entries, ask, save = self.run_review({}, fake_youtube([({"status": "200"}, self.STATS)]))
        self.assertEqual(result["plan"], "More size comparisons")
        self.assertEqual(result["updated"], "2026-11-25")
        self.assertEqual(entries[0]["stats"]["views"], 900)
        self.assertIn("900", ask.call_args.args[1])
        self.assertLess(ask.call_args.args[1].index("Title 0"), ask.call_args.args[1].index("Title 1"))
        self.assertIn("| 2026-11-10 | 900 |", report)
        save.assert_called_once()

    def test_recent_hit_steers_the_next_videos(self):
        with mock.patch.object(config, "FOLLOW_DAYS", 30):  # the sample Shorts are about two weeks old
            result, _, _, _, _ = self.run_review({}, fake_youtube([({"status": "200"}, self.STATS)]))
        self.assertEqual([w["title"] for w in result["winners"]], ["Title 0"])  # 900 views vs a median of 120
        plan = run_strategy().plan_text(result)
        self.assertTrue(plan.startswith("More size comparisons"))
        self.assertIn("Title 0 (900 views)", plan)
        self.assertIn("Never repeat", plan)
        self.assertEqual(run_strategy().plan_text({"plan": "Only this"}), "Only this")
        old = [{**row, "days_live": config.FOLLOW_DAYS + 1}
               for row in [{"title": "T", "topic": "t", "views": 900}] + [{"title": "x", "topic": "x", "views": 40}] * 2]
        self.assertEqual(run_strategy().pick_winners(old), [])  # a hit stops steering after FOLLOW_DAYS

    def test_review_waits_for_seven_days(self):
        recent = {"updated": "2026-11-20", "plan": "Keep going"}
        result, report, _, ask, _ = self.run_review(recent, None)
        self.assertEqual(result, recent)
        ask.assert_not_called()

    def test_failed_review_never_blocks_the_upload(self):
        old = {"updated": "2026-11-01", "plan": "Old plan"}
        broken = fake_youtube([({"status": "500"}, "{}")])
        result, report, _, _, _ = self.run_review(old, broken)
        self.assertEqual(result, old)
        self.assertEqual(report, "")


def run_strategy():
    from autopilot import strategy
    return strategy


if __name__ == "__main__":
    unittest.main()
