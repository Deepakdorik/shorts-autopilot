"""Settings for the cartoon story Shorts. Video size, speed and voice come from the channel's own config."""
from .. import config as channel

WIDTH, HEIGHT, FPS = channel.WIDTH, channel.HEIGHT, channel.FPS
MIN_SECONDS, MAX_SECONDS = channel.MIN_SECONDS, channel.MAX_SECONDS
TTS_SAMPLE_RATE = channel.TTS_SAMPLE_RATE
SERIES_NAME = channel.CHANNEL_NAME
OUTRO_LINE = channel.OUTRO_LINE  # under "THANK YOU!" on the closing card

# The series chip on screen ("KYUN? KAISE? • EP 4")
PILLARS = {"why": {"label": "Kyun? Kaise?"}}

# What the story writer may use; the renderer draws each of these
ROLES = ("learner", "guide", "friend")
SPEAKERS = (*ROLES, "narrator")
SETTINGS = ("studio", "home", "kitchen", "street", "office", "park", "night_terrace", "market", "railway",
            "lift", "lab", "space", "sea", "sky", "factory", "black")

# Fast, big captions: 2 words at a time in large letters, like the biggest curiosity Shorts
CAPTION_WORDS = 2
CAPTION_SIZE = 96
EMOTIONS = ("happy", "smug", "angry", "shocked", "sad", "laughing", "confused", "neutral")
ACTIONS = ("idle", "jump", "shake", "walk_in", "squash", "facepalm", "wave")
CARD_KINDS = ("none", "tip", "steps", "number", "wrong_right", "word")
