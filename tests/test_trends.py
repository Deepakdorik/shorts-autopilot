"""The viral lookup: it asks for the right Shorts, keeps other people's names out, and can never stop a run."""
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from googleapiclient.discovery import build
from googleapiclient.http import HttpMockSequence

from autopilot import config, trends, youtube

NICHE = "hindi cartoon science facts"  # words both channels look for
BIG = config.TREND_MIN_VIEWS * 10


def short(video_id, title, views, duration="PT47S", channel="", description=NICHE, language="hi"):
    return {"id": video_id, "contentDetails": {"duration": duration}, "statistics": {"viewCount": str(views)},
            "snippet": {"title": title, "description": description, "tags": ["funny hindi"],
                        "channelId": channel or video_id, "defaultAudioLanguage": language}}


def service(videos):
    """A fake YouTube whose every search finds all of these videos (and one channel, which is not a video)."""
    fake = mock.Mock()
    fake.search.return_value.list.return_value.execute.return_value = {
        "items": [{"id": {"videoId": video["id"]}} for video in videos] + [{"id": {"channelId": "c"}}]}
    fake.videos.return_value.list.return_value.execute.return_value = {"items": videos}
    return fake


class ViralLookup(unittest.TestCase):
    def test_it_asks_for_the_last_days_most_viewed_hindi_shorts(self):
        fake = service([short("a", "Papa ne AC band kar diya 😂 #comedy #shorts", 1_200_000)])
        self.assertEqual(trends.popular_titles(fake), ["Papa ne AC band kar diya 😂 (1.2M views, 47 s)"])
        asked = [call.kwargs for call in fake.search.return_value.list.call_args_list]
        self.assertEqual([request["q"] for request in asked], list(config.TREND_QUERIES))
        for request in asked:
            self.assertEqual((request["type"], request["videoDuration"], request["order"], request["regionCode"]),
                             ("video", "short", "viewCount", "IN"))
            since = datetime.strptime(request["publishedAfter"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            self.assertLess(datetime.now(timezone.utc) - since, timedelta(days=config.TREND_DAYS, minutes=5))
        self.assertLessEqual(len(config.TREND_QUERIES) * 6, 50)  # 6 runs a day; both channels share 100 searches
        fake.videos.return_value.list.assert_called_once()  # each Short is read once, however many searches find it
        self.assertEqual(trends.popular_tags(), ["funny hindi"])

    def test_only_viral_hindi_shorts_like_ours_are_kept(self):
        titles = trends.popular_titles(service([
            short("small", "Chhoti si comedy", config.TREND_MIN_VIEWS - 1),
            short("second", "Bhai ki train chhoot gayi 😱", BIG),
            short("first", "Mere ghar mein chori hui", BIG * 2),
            short("again", "mere ghar mein chori hui", BIG),
            short("long", "Poori film", BIG * 9, duration="PT4M"),
            short("tamil", "Ek aur kahani", BIG * 9, language="ta"),
            short("vlog", "Cricket ka maza", BIG * 9, description="hindi vlog"),
            short("show", "Jethalal ki nayi dukaan", BIG * 9),
            short("creator", "Last to leave wins #MrBeast", BIG * 9),
            short("rhyme", "Aaj Mangalwar Hai | Hindi Nursery Rhymes for Kids", BIG * 9),
            short("empty", "#comedy #shorts", BIG),
        ]))
        self.assertEqual([title.split(" (")[0] for title in titles],
                         ["Mere ghar mein chori hui", "Bhai ki train chhoot gayi 😱"])

    def test_hashtags_are_ranked_by_channel_without_spam_or_other_peoples_names(self):
        first, second = config.TRUE_HASHTAGS[:2]
        busy = [short(f"busy{n}", f"Kahani {n}", BIG + n, channel="busy", description=f"{NICHE} #Busy #{second}")
                for n in range(5)]
        others = [short(f"other{n}", f"Dhamaal {n}", BIG, description=f"{NICHE} #{first.upper()} #viral #Trending "
                        "#shorts #TMKOC #mr_beast #हिंदी") for n in range(2)]
        titles = trends.popular_titles(service(busy + others))
        self.assertEqual(len(titles), trends.MAX_PER_CHANNEL + 2)  # the busy channel cannot fill the list
        self.assertEqual(trends.viral_hashtags(), [first.lower(), *sorted(["busy", second.lower()])])
        self.assertEqual(trends.matching_hashtags(config.TRUE_HASHTAGS), [f"#{first}", f"#{second}"])

    def test_a_failed_lookup_never_stops_the_run(self):
        refused = ({"status": "403"}, json.dumps({"error": {"code": 403, "message": "quota used up"}}))
        broken = mock.Mock()
        broken.search.return_value.list.return_value.execute.side_effect = TimeoutError("slow")
        for fake in (build("youtube", "v3", developerKey="test", static_discovery=True,
                           http=HttpMockSequence([refused] * len(config.TREND_QUERIES))), broken):
            self.assertEqual(trends.popular_titles(fake), [])
            self.assertEqual(trends.popular_tags() + trends.viral_hashtags(), [])
            self.assertEqual(trends.matching_hashtags(config.TRUE_HASHTAGS), [])

    def test_an_upload_carries_the_viral_hashtags(self):
        sample = json.loads((config.ROOT / "fixtures" / "sample.json").read_text(encoding="utf-8"))
        viral = [f"#{name}" for name in config.TRUE_HASHTAGS]
        snippet = youtube.build_body({**sample, "sources": [], "viral_hashtags": viral})["snippet"]
        self.assertTrue(snippet["title"].startswith(f"{sample['title']} {viral[0]} "))
        self.assertEqual(snippet["title"].count("#"), config.TITLE_HASHTAGS)
        self.assertLessEqual(len(snippet["title"]), 100)
        self.assertIn(viral[1], snippet["description"])
        plain = youtube.build_body({**sample, "sources": []})["snippet"]
        self.assertEqual(plain["title"], sample["title"])  # nothing viral found: the title stays as written


if __name__ == "__main__":
    unittest.main()
