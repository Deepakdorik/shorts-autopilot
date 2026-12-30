"""An approved Short: only the approved file goes up, only once, and the two daily Shorts keep their places."""
import hashlib
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from autopilot import approved, config, history, science3d, youtube

MOMENT = datetime(2026, 12, 30, 17, 0, tzinfo=config.TIMEZONE)


class ApprovedTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.video, self.thumb = self.folder / "trial.mp4", self.folder / "trial-thumb.jpg"
        self.video.write_bytes(b"the approved film")
        self.thumb.write_bytes(b"cover")
        self.story = {**approved.words("bulb-film"), "md5": hashlib.md5(b"the approved film").hexdigest()}

    def faults(self, entries=()):
        return approved.problems(self.story, "bulb-film", self.video, self.thumb, list(entries))

    def test_only_the_approved_file(self):
        self.assertEqual(self.faults(), [])
        self.video.write_bytes(b"another film")
        self.assertEqual(self.faults(), ["this is not the approved video"])

    def test_recorded_as_an_extra_and_never_twice(self):
        entries, path = [], self.folder / "history.json"
        history.record(entries, MOMENT, {**self.story, "approved": "bulb-film"}, "abc", path=path)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))[0]["slot"], "extra")
        self.assertEqual(self.faults(entries), ["it is already on the channel"])
        self.assertEqual(history.can_upload(entries, MOMENT), (True, "evening"))  # the daily Short still comes

    def test_daily_shorts_are_recorded_as_before(self):
        entries = []
        history.record(entries, MOMENT, self.story, "abc", path=self.folder / "history.json")
        self.assertEqual(entries[0]["slot"], "evening")
        self.assertNotIn("approved", entries[0])
        self.assertFalse(history.can_upload(entries, MOMENT)[0])

    def test_words_are_fit_for_youtube(self):
        snippet = youtube.build_body(self.story, None)["snippet"]
        science3d.check_words(snippet)
        self.assertLessEqual(len(snippet["title"]), 100)
        self.assertIn("Sources:\nhttps://", snippet["description"])
        self.assertIn(self.story["format"], config.FORMATS)

    def test_strange_names_are_refused(self):
        with self.assertRaises(ValueError):
            approved.words("../state/history")

    def test_a_check_uploads_nothing(self):
        with mock.patch.object(approved, "words", return_value=self.story), \
                mock.patch.object(history, "load", return_value=[]), \
                mock.patch.object(youtube, "service", side_effect=AssertionError("must not connect")):
            approved.post("bulb-film", self.folder, only_check=True)


if __name__ == "__main__":
    unittest.main()
