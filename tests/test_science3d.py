"""The 3D science stories: checks, the finished studio file, the improvement loop and the upload."""
import json
import random
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from autopilot import brain, config, history, run, science3d, sources, trends, youtube

STUDIO = Path(__file__).resolve().parent.parent / "studio-code" / "studio"  # there in the daily runs


def line(beat, who, voice, text, step="", **more):
    return {"beat": beat, "who": who, "voice": voice, "text": text, "style": "loud, funny, fast", "face": "shocked",
            "act": "shout", "to": "danger", "others": "shocked", "sticker": "", "inside": bool(step),
            "step": step or "wander", "number_big": "", "number_label": "", **more}


def draft(third="mummy", **changes):
    story = {
        "topic": "Cut onions release a gas that makes the eyes produce tears.",
        "title": "Pyaaz kaatne par aansu kyun aate hain? 😭", "hook_top": "PYAAZ KE", "hook_big": "ANDAR KAUN HAI?",
        "emoji": "🧅", "place": "kitchen", "world": "box", "hue": "purple",
        "crowd": "gas", "crowd_name": "PYAAZ KI GAS", "rival": "water",
        "rival_name": "AANSU", "ask_top": "PYAAZ KAATTE WAQT", "ask_big": "ROTE HO YA NAHI?", "description": "Pyaaz ka raaz andar se dekho.\nTum rote ho?",
        "tags": ["pyaaz se aansu kyun aate hain", "onion science", "science facts hindi", "why onions make you cry",
                 "pyaaz ka raaz"],
        "hashtags": ["#Onion", "#KitchenScience", "#Pyaaz"], "third": third,
        "lines": [
            line("hook", "kabir", "मम्मी! प्याज़ मुझे क्यों रुला रहा है?", "Mummy! Pyaaz mujhe kyun rula raha hai?"),
            line("stop", "zoya", "रुको! ये हमला है!", "Ruko! Yeh hamla hai!"),
            line("talk", "zoya", "चलो, इसके अंदर कूदते हैं!", "Chalo, iske andar koodte hain!"),
            line("worse", "zoya", "देखो! कटते ही प्याज़ से गैस निकलती है!", "Dekho! Katte hi pyaaz se gas nikalti hai!", "trap"),
            line("talk", "kabir", "ये तो मेरी तरफ़ आ रही है!", "Yeh toh meri taraf aa rahi hai!", "rise"),
            line("worse", "zoya", "आँख के पानी से मिलकर जलन करती है!", "Aankh ke paani se milkar jalan karti hai!", "stick",
                 number_big="2 CHEEZEIN", number_label="milkar jalan"),
            line("climax", "zoya", "फिर दिमाग़ बोलता है, आँसू छोड़ो!", "Phir dimaag bolta hai, aansu chhodo!", "burst"),
            line("twist", third, "मतलब तू प्याज़ से हार गया?", "Matlab tu pyaaz se haar gaya?"),
            line("end", "kabir", "मैं रो नहीं रहा, प्याज़ है!", "Main ro nahi raha, pyaaz hai!"),
        ],
        "recap": [{"voice": "काटो तो गैस", "text": "Kaato toh gas"},
                  {"voice": "गैस से जलन", "text": "Gas se jalan"},
                  {"voice": "आँसू से सफ़ाई", "text": "Aansu se safai"}],
    }
    return {**story, **changes}


PACK = [{"title": f"Onion {n}", "url": f"https://en.wikipedia.org/wiki/Onion_{n}", "text": "Onions release a gas. " * 40}
        for n in (1, 2)]


class Stories(unittest.TestCase):
    def test_a_good_draft_passes(self):
        self.assertEqual(science3d.problems(science3d.tidy(draft())), [])

    def test_mistakes_are_named_and_most_can_be_repaired(self):
        def broken(change):
            story = draft()
            change(story)
            return science3d.problems(science3d.tidy(story))

        cases = {
            "inside must be true": lambda s: s["lines"][5].update(inside=False),
            "beats must go": lambda s: s["lines"][1].update(beat="talk"),
            "voice must be Devanagari": lambda s: s["lines"][2].update(voice="Chalo इसके अंदर कूदते हैं!"),
            "they must match": lambda s: s["lines"][2].update(text="Chalo andar"),
            "only kabir and zoya": lambda s: s["lines"][4].update(who="mummy"),
            "must be a question": lambda s: s["lines"][0].update(voice="प्याज़ ने रुला दिया!", text="Pyaaz ne rula diya!"),
            "line 4 must already be inside": lambda s: s["lines"].insert(3, line("talk", "kabir", "मुझे डर लगता है!", "Mujhe darr lagta hai!")),
            "joined by YA": lambda s: s.update(ask_big="KYUN ROTE HO?"),
            "exactly one emoji": lambda s: s.update(emoji="onion"),
            "funny taunt": lambda s: s.update(hook_big="THAPPAD KYUN?"),
            "recap needs exactly 3": lambda s: s["recap"].pop(),
            "different steps": lambda s: [row.update(step="trap") for row in s["lines"]],
        }
        for expected, change in cases.items():
            with self.subTest(expected):
                issues = broken(change)
                self.assertIn(expected, "; ".join(issues))
                self.assertTrue(science3d.revisable(issues))
        for change in (lambda s: s.update(title="Doraemon ka pyaaz itna rulata kyun hai? 😭"),
                       lambda s: s.update(description="Is bimari ka ilaj dekho")):
            self.assertFalse(science3d.revisable(broken(change)))

    def test_the_fact_checker_sees_everything_on_screen(self):
        seen = json.dumps(science3d.view(science3d.tidy(draft())), ensure_ascii=False)
        for shown in ("2 CHEEZEIN", "PYAAZ KI GAS", "Kaato toh gas", "are locked in", "ANDAR KAUN HAI?"):
            self.assertIn(shown, seen)

    def test_the_finished_file_has_what_the_studio_needs(self):
        story = science3d.finish({**science3d.tidy(draft()), "sources": ["https://x"], "format": "story"}, random.Random(3))
        beats = [row["beat"] for row in story["lines"]]
        self.assertEqual(beats[-4:], ["climax", "recap", "twist", "end"])
        inside = [row["beat"] for row in story["lines"] if row.get("show") == "inside"]
        self.assertEqual(inside[-2:], ["climax", "recap"])  # the answer is seen once more, not told by a talking head
        self.assertEqual(story["lines"][-1]["to"], "viewer")
        self.assertEqual([row["id"] for row in story["lines"]], list(range(1, len(beats) + 1)))
        self.assertEqual((story["kind"], story["show"], story["cast"]), ("lens-kitchen", "inside", ["kabir", "zoya", "mummy"]))
        self.assertEqual(set(story["voices"]), set(story["cast"]))
        self.assertEqual(story["ask"], ["PYAAZ KAATTE WAQT", "ROTE HO YA NAHI?"])
        recap = story["lines"][-3]
        self.assertFalse(re.search(r"[A-Za-z0-9]", recap["voice"]))
        spoken = recap["text"].split()
        self.assertEqual([spoken[step["word"]] for step in story["recap"]], ["Kaato", "Gas", "Aansu"])
        self.assertEqual(len(recap["voice"].split()), len(spoken))
        self.assertEqual([row["number"] for row in story["lines"] if "number" in row],
                         [{"big": "2 CHEEZEIN", "label": "MILKAR JALAN"}])
        body = youtube.build_body(story)["snippet"]
        self.assertIn("https://x", body["description"])

    def test_the_family_member_outside_changes(self):
        entries, seen = [], []
        for _ in range(len(science3d.THIRD)):
            seen.append(science3d.third_person(entries))
            entries.append({"third": seen[-1]})
        self.assertEqual(set(seen), set(science3d.THIRD))
        self.assertEqual(science3d.third_person(entries), seen[0])

    @unittest.skipUnless(STUDIO.is_dir(), "the studio is only next to it in the daily runs")
    def test_the_studio_can_draw_all_of_it(self):
        code = (STUDIO / "inside.js").read_text(encoding="utf-8")
        names = {what: set(re.findall(r"'(\w+)'", re.search(rf"export const {what} = \[(.*?)\]", code)[1]))
                 for what in ("WORLDS", "STEPS")}
        self.assertEqual(names["WORLDS"], set(science3d.WORLDS))
        self.assertEqual(names["STEPS"], set(science3d.STEPS))
        for what, wanted in (("HUES", science3d.HUES), ("CROWDS", science3d.CROWDS)):
            block = re.search(rf"export const {what} = \{{(.*?)\}};", code)[1]
            self.assertLessEqual(set(wanted), set(re.findall(r"(\w+):", block)))  # the studio may know more


class Flow(unittest.TestCase):
    def go(self, scores, facts=()):
        """Runs the whole writing loop with made-up answers; scores: the judge's marks, one per draft; facts: the
        fact-checker's answers (True once they run out)."""
        asked, marks, facts = [], iter(scores), iter(facts)

        def ask(_session, prompt, schema, max_tokens=8000):
            if schema is science3d.SCHEMA:
                asked.append("revise" if "<draft>" in prompt else "write")
                third = re.search(r"^- (\w+): .* Speaks only outside", prompt, re.MULTILINE)[1]
                return {key: value for key, value in draft(third).items() if key != "third"}
            if schema is brain.VERDICT_SCHEMA:
                fact = next(facts, True)
                return {"approved": fact, "problems": [] if fact else ["wrong"], "supporting_urls": [p["url"] for p in PACK]}
            mark = next(marks)
            return {**{field: mark for field in brain.VIRAL_FIELDS}, "fixes": ["make the hook louder"]}

        pick = {"question": "Pyaaz rulata kyun hai", "topic": "Onions release a gas", "wikipedia_terms": ["Onion"]}
        with mock.patch.object(brain, "ask", ask), mock.patch.object(brain, "pick_question", return_value=pick), \
                mock.patch.object(sources, "wiki_pack", return_value=PACK), \
                mock.patch.object(trends, "popular_titles", return_value=[]), mock.patch("builtins.print"):
            return run.create_story_short(None, None, [], {}, three_d=True), asked

    def test_a_strong_story_is_taken_at_once(self):
        short, asked = self.go([9])
        self.assertEqual((asked, short["style"], len(short["sources"])), (["write"], "3d", 2))
        self.assertEqual(science3d.finish(short, random.Random(1))["third"], short["third"])

    def test_a_close_one_is_improved_and_the_pass_mark_holds(self):
        self.assertEqual(self.go([6, 9])[1], ["write", "revise"])
        with self.assertRaises(RuntimeError):
            self.go([6] * 5)
        with self.assertRaises(RuntimeError):
            self.go([9, 9, 9], facts=[False] * 99)

    def test_the_best_close_one_gets_extra_rounds_before_the_slot_stays_empty(self):
        short, asked = self.go([5, 5, 6, 8])  # the close one came last: it is still improved
        self.assertEqual((asked, short["style"]), (["write", "write", "write", "revise"], "3d"))
        self.assertEqual(self.go([6, 5, 5, 5, 7])[1], ["write", "revise", "write", "revise", "revise"])
        self.assertEqual(self.go([7, 5, 5])[1], ["write", "revise", "write"])  # good enough: no extra rounds
        with self.assertRaises(RuntimeError):
            self.go([5, 5, 5])  # nothing close: no extra rounds

    def test_a_claim_without_a_source_is_taken_out_and_checked_again(self):
        self.assertEqual(self.go([9], facts=[False, True])[1], ["write", "revise"])
        self.assertEqual(self.go([9], facts=[False, False, True])[1], ["write", "revise", "write"])  # only one second chance

    def test_upload_is_checked_and_remembered(self):
        story = science3d.finish({**science3d.tidy(draft()), "sources": ["https://x"], "format": "story", "style": "3d"},
                                 random.Random(3))
        with tempfile.TemporaryDirectory() as folder, mock.patch("builtins.print"):
            work, saved = Path(folder), []
            (work / "daily.json").write_text(json.dumps(story), encoding="utf-8")
            (work / "video.mp4").write_bytes(b"x")
            with mock.patch.multiple(youtube, service=mock.DEFAULT, check_channel=mock.DEFAULT, set_thumbnail=mock.DEFAULT,
                                     go_live_time=mock.Mock(return_value=None), upload=mock.Mock(return_value="abc")), \
                    mock.patch.object(history, "load", side_effect=lambda: []), \
                    mock.patch.object(history, "save", lambda entries, path: saved.extend(entries)):
                science3d.send(work, work / "video.mp4", work / "thumb.jpg")
                self.assertEqual((saved[0]["video_id"], saved[0]["style"], saved[0]["third"]), ("abc", "3d", "mummy"))
                story["description"] = "Jaise Doraemon karta hai"
                (work / "daily.json").write_text(json.dumps(story), encoding="utf-8")
                with self.assertRaises(RuntimeError):
                    science3d.send(work, work / "video.mp4", work / "thumb.jpg")
            self.assertEqual(len(saved), 1)

    def test_nothing_is_uploaded_when_the_slot_is_taken(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch("builtins.print"):
            (Path(folder) / "daily.json").write_text("{}", encoding="utf-8")
            with mock.patch.object(history, "can_upload", return_value=(False, "taken")), \
                    mock.patch.object(youtube, "upload") as upload:
                science3d.send(Path(folder), Path(folder) / "v", Path(folder) / "t")
            upload.assert_not_called()


if __name__ == "__main__":
    unittest.main()
