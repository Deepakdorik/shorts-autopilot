"""Cartoon story Shorts: checks, rendering and the safe flow, with fake services (nothing is uploaded)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from autopilot import brain, config, quality, run, sources, trends, youtube
from autopilot.toon import render as toon_render

STORY_PATH = config.ROOT / "fixtures" / "story-sample.json"
STORY = json.loads(STORY_PATH.read_text(encoding="utf-8"))
PACK = [{"title": "Pressure cooking", "url": "https://en.wikipedia.org/wiki/Pressure_cooking", "text": "x" * 500},
        {"title": "Boiling point", "url": "https://en.wikipedia.org/wiki/Boiling_point", "text": "y" * 500}]


VIRAL = {"hook": 9, "relatable": 8, "emotion": 8, "escalation": 8, "ending": 9, "title": 8, "fixes": []}


def story() -> dict:
    return json.loads(json.dumps(STORY))


class StoryChecks(unittest.TestCase):
    def test_sample_passes(self):
        self.assertEqual(quality.problems(STORY), [])

    def test_daily_runs_stay_on_facts_until_approved(self):
        self.assertEqual(config.SHORT_STYLE, "facts")

    def test_bad_stories_are_rejected(self):
        bad = story()
        bad["scenes"][1]["caption"] = "Ye dawai hai"
        self.assertTrue(any("blocked" in issue for issue in quality.problems(bad)))
        bad = story()
        for scene in bad["scenes"][1:-1]:
            scene["card"] = {"kind": "tip", "heading": "Tip", "lines": ["Ek line"]}
        self.assertIn("use at most 2 cards", " ".join(quality.problems(bad)))
        bad = story()
        bad["scenes"][-1]["speaker"] = "learner"
        self.assertIn("a black scene is the narrator only", " ".join(quality.problems(bad)))
        bad = story()
        bad["scenes"][0] = {**bad["scenes"][-1]}
        self.assertIn("scene 1 must not be black", " ".join(quality.problems(bad)))
        bad = story()
        bad["cast"] = ["learner", "friend"]
        self.assertIn("cast must be learner and guide", " ".join(quality.problems(bad)))

    def test_soft_endings_and_long_lines_are_rejected(self):
        bad = story()
        bad["scenes"][-1]["setting"] = "kitchen"
        self.assertIn("the last scene must be a black narrator scene", " ".join(quality.problems(bad)))
        bad = story()
        bad["scenes"][2]["voice_text"] = " ".join(["शब्द"] * 30)
        self.assertIn("at most 22 words per scene", " ".join(quality.problems(bad)))

    def test_fact_check_sees_the_cards(self):
        prompts = []

        def fake_ask(session, prompt, schema):
            prompts.append(prompt)
            return {"approved": True, "problems": [], "supporting_urls": [page["url"] for page in PACK]}

        with mock.patch.object(brain, "ask", side_effect=fake_ask):
            verdict = brain.fact_check(None, STORY, PACK)
        self.assertIn("Seeti ka raaz", prompts[0])
        self.assertEqual(len(verdict["supporting_urls"]), 2)


class StoryVideo(unittest.TestCase):
    def test_every_short_ends_with_thank_you_and_subscribe(self):
        from autopilot import render, voice

        with mock.patch.object(config, "TTS_PROVIDER", "dry"):
            clips = voice.synthesize(story())
        self.assertEqual(len(clips), len(story()["scenes"]) + 1)  # one extra clip for the spoken thank-you
        self.assertIn("subscribe", config.OUTRO_VOICE.lower())
        _, durations = toon_render.mix_audio(clips, story(), 1, config.TTS_SAMPLE_RATE)
        self.assertEqual(len(durations), len(story()["scenes"]) + 1)
        card = toon_render.draw_outro(toon_render.Stage(story()), 1.0, 2.5, .5, 30.0, 31.0)
        self.assertEqual(card.getpixel((config.WIDTH // 2 - 30, toon_render.CAPTION_Y + 60 - 50)),
                         toon_render.SUBSCRIBE_RED)
        facts = json.loads((config.ROOT / "fixtures" / "sample.json").read_text(encoding="utf-8"))
        card = render.draw_outro(render.Stage(facts), 1.0, 30.0, 31.0)
        self.assertEqual(card.getpixel((config.WIDTH // 2 - 30, 860 - 50)), render.SUBSCRIBE_RED)

    def test_every_scene_draws(self):
        stage = toon_render.Stage(story())
        scenes = story()["scenes"]
        for index, scene in enumerate(scenes):
            image = toon_render.draw_scene(stage, scene, .6, 2.0, .5, 1.0 + index, 30.0, index == 0,
                                           scenes[index - 1] if index else None, index == len(scenes) - 1)
            self.assertEqual(image.size, (config.WIDTH, config.HEIGHT))

    def test_every_topic_scene_draws(self):
        from autopilot.toon import config as toon

        stage = toon_render.Stage(story())
        corners = set()
        for setting in toon.SETTINGS:
            scene = {**story()["scenes"][2], "setting": setting}
            if setting == "black":
                scene["speaker"] = "narrator"
            image = toon_render.draw_scene(stage, scene, .6, 2.0, .4, 2.0, 30.0, False)
            self.assertEqual(image.size, (config.WIDTH, config.HEIGHT), setting)
            if setting != "black":
                corners.add(toon_render.background(setting).getpixel((540, 400))[:3])
        self.assertGreater(len(corners), 10)  # each place really looks different

    def test_custom_thumbnail(self):
        from PIL import Image

        from autopilot.toon import story_thumb

        with tempfile.TemporaryDirectory() as folder:
            path = story_thumb.make(story(), Path(folder) / "thumb.jpg")
            self.assertLess(path.stat().st_size, 2_000_000)
            with Image.open(path) as image:
                self.assertEqual(image.size, (config.WIDTH, config.HEIGHT))
        self.assertEqual(story_thumb.hook_text(STORY), "COOKER KYUN CHILLATA?")
        bad = story()
        bad["thumbnail_text"] = "SHOCKING SECRET REVEALED NOW"
        self.assertIn("thumbnail_text", " ".join(quality.problems(bad)))

    def test_fact_check_sees_the_thumbnail_words(self):
        prompts = []
        with mock.patch.object(brain, "ask", side_effect=lambda s, prompt, schema: prompts.append(prompt) or
                               {"approved": True, "problems": [], "supporting_urls": []}):
            brain.fact_check(None, STORY, PACK)
        self.assertIn("COOKER KYUN CHILLATA?", prompts[0])

    def test_channel_name_and_series_chip(self):
        stage = toon_render.Stage(story())
        self.assertEqual(stage.series_name, "Sach Mein Science")
        self.assertTrue(stage.series_label.startswith("KYUN? KAISE?"))

    def test_fixture_uses_the_story_renderer_and_is_never_uploaded(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(config, "OUTPUT_DIR", Path(folder)), \
                mock.patch.object(config, "TTS_PROVIDER", "dry"), \
                mock.patch.object(toon_render, "render", return_value=40.0) as story_render, \
                mock.patch.object(run.render, "render", side_effect=AssertionError("used the fact renderer")), \
                mock.patch.object(youtube, "upload", side_effect=AssertionError("fixture reached upload")):
            self.assertEqual(run.main(["--fixture", str(STORY_PATH)]), 0)
        story_render.assert_called_once()


class StoryFlow(unittest.TestCase):
    def patches(self, pack):
        core = {key: STORY[key] for key in ("topic", "title", "thumbnail_text", "description", "tags", "hashtags",
                                            "cast", "scenes")}
        question = {"question": "Pressure cooker seeti kyun maarta hai?", "topic": STORY["topic"],
                    "wikipedia_terms": ["Pressure cooking", "Boiling point", "Steam"]}
        verdict = {"approved": True, "problems": [], "supporting_urls": [page["url"] for page in PACK]}
        return [mock.patch.object(trends, "popular_titles", return_value=[]),
                mock.patch.object(brain, "pick_question", return_value=question),
                mock.patch.object(sources, "wiki_pack", return_value=pack),
                mock.patch.object(brain, "write_story_short", return_value=json.loads(json.dumps(core))),
                mock.patch.object(brain, "fact_check", return_value=verdict),
                mock.patch.object(brain, "viral_check", return_value={**VIRAL, "average": 8.5, "lowest": 8})]

    def test_story_passes_checks_and_fact_check(self):
        patches = self.patches(PACK)
        for patch in patches:
            patch.start()
        try:
            short = run.create_story_short(None, None, [], {})
        finally:
            for patch in patches:
                patch.stop()
        self.assertEqual((short["style"], short["pillar"], short["episode"]), ("story", "why", 1))
        self.assertEqual(len(short["sources"]), 2)
        self.assertIn("cast_seed", short)

    def test_a_draft_with_small_problems_is_fixed_not_rewritten(self):
        short_draft = {key: STORY[key] for key in ("topic", "title", "thumbnail_text", "description", "tags",
                                                   "hashtags", "cast", "scenes")}
        short_draft = json.loads(json.dumps(short_draft))
        short_draft["scenes"] = short_draft["scenes"][:6]  # too few scenes and a soft ending
        patches = self.patches(PACK)
        patches[3] = mock.patch.object(brain, "write_story_short", return_value=short_draft)
        fixed = {key: STORY[key] for key in short_draft}
        patches.append(mock.patch.object(brain, "revise_story_short", return_value=json.loads(json.dumps(fixed))))
        mocks = [patch.start() for patch in patches]
        try:
            short = run.create_story_short(None, None, [], {})
        finally:
            for patch in patches:
                patch.stop()
        self.assertEqual(mocks[3].call_count, 1)  # written once
        self.assertEqual(mocks[6].call_count, 1)  # then fixed once
        self.assertEqual((short["style"], len(short["scenes"])), ("story", len(STORY["scenes"])))
        self.assertTrue(run.story_revisable(["needs 7 to 10 short scenes, got 6"]))
        self.assertFalse(run.story_revisable(["blocked topic word: virus"]))

    def test_viral_qc_rewrites_weak_stories(self):
        weak = {**VIRAL, "hook": 5, "average": 6.0, "lowest": 5, "fixes": ["open on the cooker exploding"]}
        strong = {**VIRAL, "average": 8.5, "lowest": 8}
        patches = self.patches(PACK)
        patches[5] = mock.patch.object(brain, "viral_check", side_effect=[weak, strong])
        mocks = [patch.start() for patch in patches]
        try:
            run.create_story_short(None, None, [], {})
        finally:
            for patch in patches:
                patch.stop()
        self.assertEqual(mocks[3].call_count, 2)  # the weak story was rewritten
        self.assertIn("open on the cooker exploding", mocks[3].call_args_list[1].args[4])
        patches = self.patches(PACK)
        patches[5] = mock.patch.object(brain, "viral_check", return_value=weak)
        for patch in patches:
            patch.start()
        try:
            with self.assertRaises(RuntimeError):
                run.create_story_short(None, None, [], {})  # never good enough: the slot is skipped
        finally:
            for patch in patches:
                patch.stop()

    def test_too_few_sources_is_never_written(self):
        patches = self.patches(PACK[:1])
        mocks = [patch.start() for patch in patches]
        try:
            with self.assertRaises(RuntimeError):
                run.create_story_short(None, None, [], {})
            self.assertFalse(mocks[3].called)  # the script is never written without 2 sources
        finally:
            for patch in patches:
                patch.stop()


if __name__ == "__main__":
    unittest.main()
