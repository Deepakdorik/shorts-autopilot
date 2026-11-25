"""Tests the whole flow with fake services: nothing is uploaded and no API is called."""
import base64
import io
import json
import os
import tempfile
import unittest
import wave
from datetime import datetime
from pathlib import Path
from unittest import mock

import numpy as np
from googleapiclient.discovery import build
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
CHART = json.dumps({"items": [{
    "snippet": {"title": "Popular science clip"},
    "contentDetails": {"duration": "PT45S"},
    "statistics": {"viewCount": "1000"},
}]})


def script() -> dict:
    return {key: SAMPLE[key] for key in ("topic", "title", "description", "tags", "scenes")}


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


def fake_youtube(responses):
    return build("youtube", "v3", developerKey="test", http=HttpMockSequence(responses), static_discovery=True)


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
        return fake_youtube([({"status": "200"}, CHART)] * 2)

    def test_short_passes_after_fact_check_retry(self):
        fake = FakeGemini([BAD, GOOD])
        short = run.create_short(fake, self.chart(), [])
        self.assertEqual(short["sources"], [p["url"] for p in PACK])  # invented URL removed
        retry_prompt = fake.requests[3][2]["input"]
        self.assertIn("number is wrong", retry_prompt)
        for url, headers, body in fake.requests:
            self.assertTrue(url.endswith("/v1beta/interactions"))
            self.assertEqual(headers["x-goog-api-key"], "test-key")
            self.assertNotIn("key=", url)
            self.assertNotIn("tools", body)  # Search grounding is not free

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
        pcm = np.concatenate([tone, np.zeros(rate // 3, dtype=np.int16), tone])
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
                mock.patch.object(voice.requests, "post", return_value=FakeResponse(payload)):
            clips = voice.synthesize(short)
        self.assertEqual(sum(len(clip) for clip in clips), len(pcm))
        self.assertLess(abs(len(clips[0]) - (rate * 3 + rate // 6)), rate // 5)


class Upload(unittest.TestCase):
    def test_only_the_configured_channel_is_allowed(self):
        right = json.dumps({"items": [{"snippet": {"customUrl": config.CHANNEL_HANDLE}}]})
        wrong = json.dumps({"items": [{"snippet": {"customUrl": "@bgminews7424"}}]})
        youtube.check_channel(fake_youtube([({"status": "200"}, right)]))
        with self.assertRaises(RuntimeError):
            youtube.check_channel(fake_youtube([({"status": "200"}, wrong)]))

    def test_upload_sends_correct_metadata(self):
        short = {**SAMPLE, "sources": [p["url"] for p in PACK]}
        body = youtube.build_body(short)
        self.assertFalse(body["status"]["selfDeclaredMadeForKids"])
        self.assertIn(PACK[0]["url"], body["snippet"]["description"])
        self.assertIn("AI tools", body["snippet"]["description"])
        service = fake_youtube([
            ({"status": "200", "location": "http://upload.test/resume"}, ""),
            ({"status": "200"}, json.dumps({"id": "abc123"})),
        ])
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "test.mp4"
            video.write_bytes(b"0" * 2048)
            self.assertEqual(youtube.upload(service, short, video), "abc123")


if __name__ == "__main__":
    unittest.main()
