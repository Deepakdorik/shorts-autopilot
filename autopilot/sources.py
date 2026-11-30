"""Collects current science news and reference text from free public sources."""
import html
import re
import time
import xml.etree.ElementTree as ET

import requests

from . import config
from .quality import BLOCKED_TOPICS

WIKI_API = "https://en.wikipedia.org/w/api.php"
TAGS = re.compile(r"<[^>]+>")
PARAGRAPHS = re.compile(r"<p\b[^>]*>(.*?)</p>", re.IGNORECASE | re.DOTALL)
SCRIPTS = re.compile(r"<(script|style)\b.*?</\1>", re.IGNORECASE | re.DOTALL)
MIN_SOURCE_CHARS = 400


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAGS.sub(" ", text or ""))).strip()


def _child_text(item, name: str) -> str:
    for child in item:
        if child.tag.rsplit("}", 1)[-1] == name and child.text:
            return child.text
    return ""


def _link(item) -> str:
    for child in item:
        if child.tag.rsplit("}", 1)[-1] == "link":
            return (child.text or child.attrib.get("href", "")).strip()
    return ""


def headlines(session, per_feed: int = 12) -> list[dict]:
    """Return recent safe headlines. A feed that is down is skipped."""
    found, seen = [], set()
    for feed in config.FEEDS:
        try:
            response = session.get(feed, timeout=25)
            response.raise_for_status()
            root = ET.fromstring(response.content)
        except (requests.RequestException, ET.ParseError) as error:
            print(f"Feed skipped ({feed}): {type(error).__name__}")
            continue
        items = [node for node in root.iter() if node.tag.rsplit("}", 1)[-1] in ("item", "entry")]
        for item in items[:per_feed]:
            title = clean(_child_text(item, "title"))
            url = _link(item)
            summary = clean(_child_text(item, "description") or _child_text(item, "summary"))[:400]
            if not title or not url.startswith("https://") or url in seen:
                continue
            if BLOCKED_TOPICS.search(f"{title} {summary}"):
                continue
            seen.add(url)
            found.append({"title": title, "url": url, "summary": summary})
    return found


def article_text(session, url: str, limit: int = 7000) -> str:
    try:
        response = session.get(url, timeout=25)
        response.raise_for_status()
    except requests.RequestException:
        return ""
    page = SCRIPTS.sub(" ", response.text)
    paragraphs = [clean(match) for match in PARAGRAPHS.findall(page)]
    return " ".join(p for p in paragraphs if len(p) > 60)[:limit]


def _wiki_get(session, params: dict):
    """Call Wikipedia politely, waiting whenever it asks us to slow down."""
    for _ in range(3):
        response = session.get(WIKI_API, timeout=25, params=params)
        if response.status_code != 429:
            response.raise_for_status()
            time.sleep(1)
            return response.json()
        try:
            wait = int(response.headers.get("retry-after", 10))
        except ValueError:
            wait = 10
        time.sleep(min(wait + 1, 45))
    raise requests.RequestException("Wikipedia is rate limiting this run")


def wikipedia(session, term: str, limit: int = 7000) -> dict | None:
    try:
        found = _wiki_get(session, {
            "action": "query", "format": "json", "list": "search", "srsearch": term, "srlimit": 1,
        })
        results = found["query"]["search"]
        if not results:
            return None
        page = _wiki_get(session, {
            "action": "query", "format": "json", "prop": "extracts|info", "inprop": "url",
            "explaintext": 1, "exlimit": 1, "redirects": 1, "titles": results[0]["title"],
        })
        data = next(iter(page["query"]["pages"].values()))
    except (requests.RequestException, KeyError, ValueError, StopIteration):
        return None
    text = data.get("extract", "")[:limit]
    return {"title": data.get("title", term), "url": data.get("fullurl", ""), "text": text} if text else None


def build_pack(session, headline: dict, terms: list[str]) -> list[dict]:
    """Return the only material the script is allowed to state facts from."""
    pack = []
    body = article_text(session, headline["url"]) or headline["summary"]
    if len(body) >= MIN_SOURCE_CHARS:
        pack.append({"title": headline["title"], "url": headline["url"], "text": body})
    for term in terms[:2]:
        page = wikipedia(session, term)
        if page and len(page["text"]) >= MIN_SOURCE_CHARS and all(page["url"] != p["url"] for p in pack):
            pack.append(page)
    return pack


def wiki_pack(session, terms: list[str]) -> list[dict]:
    """Sources for an evergreen "kyun / kaise" question: up to 3 Wikipedia pages (no news article needed)."""
    pack = []
    for term in terms[:3]:
        page = wikipedia(session, term)
        if (page and len(page["text"]) >= MIN_SOURCE_CHARS and not BLOCKED_TOPICS.search(page["title"])
                and all(page["url"] != p["url"] for p in pack)):
            pack.append(page)
    return pack
