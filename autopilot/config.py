"""Channel settings. Change the values here; secrets stay in environment variables."""
import os
from datetime import timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "output"
HISTORY_FILE = ROOT / "state" / "history.json"
STRATEGY_FILE = ROOT / "state" / "strategy.json"
REPORT_FILE = ROOT / "state" / "weekly-report.md"

# Channel
CHANNEL_NAME = "Sach Mein Science"
CHANNEL_HANDLE = "@sachmeinscience"  # Uploads are refused on any other channel
NICHE = "science and amazing facts"
LANGUAGE = "Hinglish"
REGION = "IN"
TIMEZONE = timezone(timedelta(hours=5, minutes=30))
MAX_UPLOADS_PER_DAY = 2
# Good viewing windows (India time, start hour to end hour). A Short finished outside them is uploaded as private
# and YouTube makes it public in the next window (GitHub often runs the job hours late). Moved on 26 Dec 2026 from
# 9 AM and 6 PM, when people are at work or on the way: half of the 9 AM Shorts stayed under about 220 views and half of
# the 6 PM ones under 290, but the ones after 8 PM got about 700. Noon is the best hour on the cartoon channel.
LIVE_WINDOWS = ((12, 15), (20, 23))
LIVE_GAP = timedelta(minutes=60)  # at least this much time between two of our Shorts
PRIVACY_STATUS = os.getenv("PRIVACY_STATUS", "public")
YOUTUBE_CATEGORY_ID = "27"  # Education

# The viral lookup before every new story (trends.py): the most-viewed Hindi Shorts of the last TREND_DAYS days for
# these searches, kept if they are about our kind of video (TREND_WORDS) and reached TREND_MIN_VIEWS. The two
# channels share 100 free searches a day; every story costs one per line here.
TREND_QUERIES = ("science facts hindi", "kaise kaam karta hai science", "kyun hota hai facts hindi",
                 "science animation hindi")
TREND_WORDS = "scien|fact|साइंस|विज्ञान|फैक्ट|रोचक"
TREND_DAYS = 10
TREND_MIN_VIEWS = 20_000

# Always added to the description; YouTube shows the first 3 hashtags above the title
BASE_HASHTAGS = ("#Shorts", "#ScienceInHindi", "#SachMeinScience")
# Popular hashtags that are true for every Short here. The viral lookup decides which of them each upload carries:
# the ones most of this week's viral Shorts use.
TRUE_HASHTAGS = ("Science", "ScienceFacts", "ScienceInHindi", "HindiScience", "ScienceShorts", "Facts", "HindiFacts",
                 "FactsInHindi", "AmazingFacts", "InterestingFacts", "Knowledge", "DidYouKnow", "Education",
                 "Animation")
TITLE_HASHTAGS = 2  # how many of them end the title
# Hashtags that say nothing about the video
SPAM_HASHTAGS = {"viral", "viralvideo", "viralshorts", "trending", "trend", "fyp", "foryou", "foryoupage", "explore",
                 "explorepage", "shortsfeed", "youtubeshorts", "subscribe", "like", "ytshorts", "shortsvideo",
                 "shortvideo", "trendingshorts", "shortsviral", "viralvideos", "trendingvideo"}

# Never repeat: a topic or title sharing this share of its key words with an earlier one is rejected
REPEAT_SIMILARITY = 0.6

# Weekly review: every 7 days, read view counts and set the next week's strategy
STRATEGY_DAYS = 1  # reviewed every day, so each new Short learns from yesterday
MIN_REVIEW_AGE_HOURS = 20  # judge a Short once it has had most of a day to be shown
MIN_REVIEW_VIDEOS = 3
# Double down on hits: a Short with FOLLOW_FACTOR x the usual views (and at least FOLLOW_MIN_VIEWS) steers the
# next videos toward similar everyday questions for FOLLOW_DAYS days
FOLLOW_FACTOR = 3
FOLLOW_MIN_VIEWS = 300
FOLLOW_DAYS = 7

# Free Gemini models, tried in this order if one is busy or hits its free limit
TEXT_MODELS = ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
TTS_MODELS = ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts")
# If every model is busy (429/500/503), wait this many seconds and try them all again
RETRY_WAITS = (0, 60, 180, 420)  # about 11 minutes in all: busy spikes often pass
# Both channels share one free Gemini key (20 requests a day per model). Since the cartoon channel went to 3 a day
# (10 Dec 2026), 4 science rewrites + 5 cartoon rewrites ran out the free requests and the evening Short stopped
# posting. 3 attempts keeps both channels inside the free limit (15 Dec 2026).
MAX_ATTEMPTS = 3
# Viral QC (story Shorts): after the fact-check, a second judge scores the Short like a top Hindi curiosity creator
# (1 to 10 on hook, relatability, emotion, escalation, ending and title). It is posted only if the average is at
# least VIRAL_PASS_AVERAGE with no score under VIRAL_PASS_MIN; otherwise it is rewritten with the judge's fixes. If
# no attempt passes, the best fact-checked one is still posted when it averages at least VIRAL_FALLBACK_AVERAGE.
VIRAL_PASS_AVERAGE = 8.0
VIRAL_PASS_MIN = 7
VIRAL_FALLBACK_AVERAGE = 7.0
VIRAL_REPAIR_AVERAGE = 6.0  # the next attempt improves a draft this close; a weaker one is dropped for a new question
EXTRA_REPAIRS = 2  # more rounds on the best close draft before a slot stays empty (26 Dec 2026: a 6.3 was given up)

# Voice: "gemini" for real uploads, "dry" for silent local test renders
TTS_PROVIDER = os.getenv("TTS_PROVIDER", "gemini")
TTS_VOICE = "Charon"
TTS_STYLE = "a curious, warm Indian science explainer speaking natural Hinglish at a lively pace"
# Said at the very end of every Short, over a big Subscribe button (kept short: every extra second at the end lowers
# the share of viewers who watch to the end)
OUTRO_VOICE = "Thank you! Aise aur science ke sach jaanne ke liye, subscribe karo!"
OUTRO_LINE = "Aise aur science ke sach ke liye"
TTS_SAMPLE_RATE = 24000

# Free public science sources
FEEDS = (
    "https://www.nasa.gov/feed/",
    "https://www.sciencedaily.com/rss/top/science.xml",
    "https://www.livescience.com/feeds.xml",
    "https://www.sciencenews.org/feed",
)

# Video
WIDTH = 1080
HEIGHT = 1920
FPS = 30
# A finished story that reads a little fast is still posted (it once came out at 22 s and the whole day was lost)
MIN_SECONDS = 15
MAX_SECONDS = 58

# Rotated so that consecutive videos do not feel interchangeable
FORMATS = {
    "myth_buster": "Start with a belief most people hold, then prove what is actually true.",
    "what_if": "Ask a vivid what-if question and walk through the real physics or biology.",
    "size_shock": "Make an unimaginable number or scale feel real with a comparison from daily Indian life.",
    "how_it_works": "Explain the surprising mechanism behind something the viewer uses or sees every day.",
    "true_or_false": "Pose a claim, let the viewer guess, then reveal the answer and why.",
    "discovery": "Tell the story of a recent, verified scientific discovery and why it matters.",
    "countdown": "Give three connected facts, each more surprising than the last.",
}

VISUAL_KINDS = ("big_number", "bars", "scale", "timeline", "flow", "orbit", "verdict", "particles")

# "story": a real "kyun / kaise" science answer told as a tiny cartoon story with characters (the style of the
# biggest curiosity Shorts channels). "facts": the older charts-and-numbers Short. Set by the workflow.
SHORT_STYLE = os.getenv("SHORT_STYLE", "facts")
STORY_TTS_STYLE = ("an expressive Indian storyteller speaking natural Hinglish: curious and playful, a clearly "
                   "different voice for each character, and a satisfying 'aha' when the answer is revealed")
