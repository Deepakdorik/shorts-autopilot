"""Tests the 3 to 4 minute videos with fake services: nothing is uploaded and no API is called."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from PIL import Image

from autopilot import config, landscape, longform, thumbnail

SAMPLE_PATH = config.ROOT / "fixtures" / "long-sample.json"
SAMPLE = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


def sample() -> dict:
    return json.loads(json.dumps(SAMPLE))


class Checks(unittest.TestCase):
    def test_sample_passes(self):
        self.assertEqual(longform.problems(SAMPLE), [])

    def test_too_short_or_clickbait_is_rejected(self):
        bad = sample()
        bad["title"] = "You won't believe what this neutron star does"
        bad["sections"] = bad["sections"][:2]
        issues = " ".join(longform.problems(bad))
        self.assertIn("clickbait", issues)
        self.assertIn("sections", issues)

    def test_thumbnail_words_are_checked(self):
        bad = sample()
        bad["thumbnail_text"] = "SHOCKING SECRET THEY HIDE"
        self.assertTrue(any("thumbnail" in issue for issue in longform.problems(bad)))

    def test_fact_checker_sees_the_thumbnail_words(self):
        claims = longform.fact_check_input(SAMPLE)
        self.assertIn(SAMPLE["thumbnail_text"], claims["title"])
        self.assertIn(SAMPLE["thumbnail_badge"], claims["title"])
        self.assertEqual(len(claims["scenes"]), sum(len(s["scenes"]) for s in SAMPLE["sections"]))

    def test_only_length_problems_are_revised(self):
        short = sample()
        short["sections"] = [dict(section, scenes=section["scenes"][:2]) for section in short["sections"]]
        self.assertTrue(longform.revisable(longform.problems(short)))
        bait = sample()
        bait["title"] = "You won't believe what this neutron star does"
        self.assertFalse(longform.revisable(longform.problems(bait)))
        self.assertFalse(longform.revisable([]))

    def test_one_long_video_a_day(self):
        moment = datetime(2026, 11, 26, 17, 30, tzinfo=config.TIMEZONE)
        self.assertTrue(longform.can_upload([], moment)[0])
        self.assertFalse(longform.can_upload([{"date": "2026-11-26"}], moment)[0])
        self.assertTrue(longform.can_upload([{"date": "2026-11-25"}], moment)[0])


class Chapters(unittest.TestCase):
    def test_chapters_start_at_zero(self):
        text = longform.chapters(["Intro", "Kaise banta", "Andar kya", "Ant"], [0, 25.4, 70, 130], 200)
        self.assertTrue(text.startswith("0:00 Intro"))
        self.assertIn("0:25 Kaise banta", text)
        self.assertIn("1:10 Andar kya", text)

    def test_no_chapters_when_one_is_under_ten_seconds(self):
        self.assertEqual(longform.chapters(["A", "B", "C"], [0, 5, 40], 90), "")
        self.assertEqual(longform.chapters(["A", "B"], [0, 40], 90), "")


class Upload(unittest.TestCase):
    def test_body_is_an_honest_long_video(self):
        video = {**sample(), "sources": ["https://a.test/1", "https://b.test/2"]}
        body = longform.build_body(video, "0:00 Intro\n0:30 Two\n1:00 Three")
        snippet, status = body["snippet"], body["status"]
        self.assertEqual(snippet["categoryId"], "27")
        self.assertFalse(status["selfDeclaredMadeForKids"])
        self.assertNotIn("#Shorts", snippet["description"])
        self.assertIn("0:00 Intro", snippet["description"])
        self.assertIn("https://a.test/1", snippet["description"])
        self.assertIn("AI tools", snippet["description"])
        self.assertLessEqual(len(snippet["tags"]), 15)

    def test_fixture_is_never_uploaded(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(config, "OUTPUT_DIR", Path(folder)), \
                mock.patch.object(config, "TTS_PROVIDER", "dry"), \
                mock.patch.object(longform.landscape, "render", lambda *_: (174.0, [0.0, 30.0, 70.0, 110.0, 140.0])), \
                mock.patch.object(longform, "upload", side_effect=AssertionError("fixture reached upload")):
            self.assertEqual(longform.main(["--fixture", str(SAMPLE_PATH)]), 0)
            self.assertTrue(list(Path(folder).glob("long-*-thumb.jpg")))


class Pictures(unittest.TestCase):
    def test_frames_are_landscape_for_every_visual_kind(self):
        stage = landscape.LStage(SAMPLE)
        scenes, owners = landscape.flatten(SAMPLE)
        kinds = set()
        for scene, owner in zip(scenes, owners):
            if scene["visual"]["kind"] in kinds:
                continue
            kinds.add(scene["visual"]["kind"])
            for now in (1.0, 20.0):  # with and without the opening title card
                image = landscape.draw_frame(stage, SAMPLE, scene, owner, .7, 4.0, now, 174.0, True,
                                             [0.0, 30.0, 70.0, 110.0, 140.0])
                self.assertEqual(image.size, (1920, 1080))
        self.assertGreaterEqual(len(kinds), 5)

    def test_thumbnail_is_full_hd_jpeg_under_two_megabytes(self):
        with tempfile.TemporaryDirectory() as folder:
            for badge in ("1 ARAB TON", ""):
                path = Path(folder) / f"thumb-{len(badge)}.jpg"
                thumbnail.make({**sample(), "thumbnail_badge": badge}, path)
                with Image.open(path) as image:
                    self.assertEqual(image.size, (1280, 720))
                self.assertLess(path.stat().st_size, 2 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
