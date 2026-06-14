"""
trend_researcher.py — Trending Football Topic Research Module

Aggregates signals from Google Trends RSS, YouTube search suggestions,
and Reddit r/soccer to surface the hottest football topics for
YouTube Shorts content creation.

Each topic is scored on recency, search volume, competition, and
hook potential, then returned as a ranked list of structured dicts.
"""

from __future__ import annotations

import logging
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

# ---------------------------------------------------------------------------
# Path bootstrap – allow ``from config import Config`` when running from
# any working directory.
# ---------------------------------------------------------------------------
sys.path.insert(0, str(Path(__file__).parent.parent))

import requests  # noqa: E402
from config import Config  # noqa: E402

logger = logging.getLogger(__name__)


# ── Evergreen fallback topics ─────────────────────────────────────────────
EVERGREEN_TOPICS: list[dict[str, Any]] = [
    {
        "topic": "The Skibidi Toilet Lore Explained",
        "score": 0.70,
        "context": "Skibidi Toilet is a web series that has taken over the internet, featuring singing toilets and camera-headed men fighting an endless war.",
        "key_facts": [
            "Started by DaFuq!?Boom! on YouTube",
            "Features the song 'Dom Dom Yes Yes'",
            "Camera heads vs Toilet men",
            "Absolute peak brain rot"
        ],
        "hashtags": ["#skibiditoilet", "#brainrot", "#sigma", "#rizz", "#ohio"]
    },
    {
        "topic": "Are You a True Sigma Male?",
        "score": 0.68,
        "context": "The Sigma Male grindset meme is everywhere, encouraging people to be lone wolves and have W rizz.",
        "key_facts": [
            "Sigma males are lone wolves",
            "They have unspoken rizz",
            "Patrick Bateman is their idol",
            "They never skip mewing"
        ],
        "hashtags": ["#sigma", "#rizz", "#mewing", "#brainrot", "#shorts"]
    },
    {
        "topic": "The Grimace Shake Incident",
        "score": 0.65,
        "context": "The Grimace Shake trend involved people pretending to pass out or get possessed after drinking the purple McDonald's shake.",
        "key_facts": [
            "Started as a McDonald's birthday promo for Grimace",
            "Turned into a horror trend",
            "Purple shake causes instant doom",
            "Happy Birthday Grimace!"
        ],
        "hashtags": ["#grimaceshake", "#grimace", "#mcdonalds", "#brainrot", "#ohio"]
    },
    {
        "topic": "Only in Ohio Memes",
        "score": 0.64,
        "context": "The 'Only in Ohio' meme portrays the state of Ohio as a chaotic, apocalyptic wasteland where nothing is normal.",
        "key_facts": [
            "Started as a joke about Ohio being weird",
            "Now Ohio is a mythical cursed land",
            "Aliens and monsters live there",
            "Don't ever go to Ohio"
        ],
        "hashtags": ["#ohio", "#onlyinohio", "#brainrot", "#meme", "#shorts"]
    },
    {
        "topic": "Minecraft Parkour Try Not to Laugh",
        "score": 0.62,
        "context": "Watching satisfying Minecraft parkour while listening to crazy Reddit stories or brain rot audio.",
        "key_facts": [
            "Satisfying jumps",
            "Neon blocks and shaders",
            "Perfect background for storytelling",
            "The ultimate attention span test"
        ],
        "hashtags": ["#minecraft", "#parkour", "#satisfying", "#gaming", "#shorts"]
    }
]


class TrendResearcher:
    """Discovers and ranks trending football topics for Shorts scripts.

    Pulls live signals from three free sources (Google Trends RSS,
    YouTube autocomplete suggestions, Reddit r/soccer JSON API) and
    merges them into a single scored list.  Falls back to curated
    evergreen topics when all live sources fail.

    Parameters
    ----------
    config : Config, optional
        Application configuration object.  When *None* a default
        ``Config()`` instance is created.
    """

    # Base URLs used for data collection.
    _GOOGLE_TRENDS_RSS = (
        "https://trends.google.com/trending/rss?geo=US"  # All categories
    )
    _YT_SUGGEST_URL = (
        "https://suggestqueries-clients6.youtube.com/complete/search"
    )
    _REDDIT_URL = "https://www.reddit.com/r/GenAlpha/hot.json"

    # Weights for the composite score (must sum to 1.0).
    _W_RECENCY = 0.30
    _W_VOLUME = 0.25
    _W_COMPETITION = 0.20
    _W_HOOK = 0.25

    # Brain rot keywords used to filter general trends.
    _BRAINROT_KEYWORDS: set[str] = {
        "skibidi", "toilet", "ohio", "sigma", "rizz", "grimace",
        "mewing", "gyat", "alpha", "beta", "looksmaxxing", "fanum",
        "tax", "livvy", "dunne", "kai", "cenat", "ishowspeed", "speed",
        "mrbeast", "minecraft", "roblox", "gta", "parkour", "satisfying",
        "slime", "asmr", "funny", "meme", "tiktok", "viral", "trend"
    }

    def __init__(self, config: Config | None = None) -> None:
        self.config = config or Config()
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/125.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "en-US,en;q=0.9",
            }
        )
        logger.info("TrendResearcher initialised.")

    # ── Public API ─────────────────────────────────────────────────────

    def research_trends(self, top_n: int = 5) -> list[dict[str, Any]]:
        """Return the *top_n* trending football topics.

        Each topic is a dict with keys:
        ``topic``, ``score``, ``context``, ``key_facts``, ``hashtags``.

        Falls back to evergreen topics when live sources are unavailable.
        """
        logger.info("Starting trend research (top_n=%d)…", top_n)

        raw_topics: list[dict[str, Any]] = []

        # 1 — Google Trends RSS
        try:
            google_topics = self._fetch_google_trends()
            raw_topics.extend(google_topics)
            logger.info("Google Trends returned %d topics.", len(google_topics))
        except Exception:
            logger.warning("Google Trends fetch failed.", exc_info=True)

        # 2 — YouTube search suggestions
        try:
            yt_topics = self._fetch_youtube_suggestions()
            raw_topics.extend(yt_topics)
            logger.info("YouTube suggestions returned %d topics.", len(yt_topics))
        except Exception:
            logger.warning("YouTube suggestions fetch failed.", exc_info=True)

        # 3 — Reddit r/soccer
        try:
            reddit_topics = self._fetch_reddit_soccer()
            raw_topics.extend(reddit_topics)
            logger.info("Reddit r/soccer returned %d topics.", len(reddit_topics))
        except Exception:
            logger.warning("Reddit r/soccer fetch failed.", exc_info=True)

        # De-duplicate by lowercased topic string.
        seen: set[str] = set()
        unique: list[dict[str, Any]] = []
        for t in raw_topics:
            key = t["topic"].lower().strip()
            if key not in seen:
                seen.add(key)
                unique.append(t)

        # Score and sort.
        for topic in unique:
            topic["score"] = self._compute_score(topic)

        unique.sort(key=lambda t: t["score"], reverse=True)

        if unique:
            results = unique[:top_n]
            logger.info(
                "Returning %d live topics (top score=%.2f).",
                len(results),
                results[0]["score"],
            )
            return results

        # Fallback to evergreen topics.
        logger.warning("No live topics found — falling back to evergreen content.")
        fallback = random.sample(EVERGREEN_TOPICS, min(top_n, len(EVERGREEN_TOPICS)))
        return fallback

    def pick_best_topic(self) -> dict[str, Any]:
        """Convenience method — return only the #1-ranked topic."""
        trends = self.research_trends(top_n=1)
        best = trends[0]
        logger.info("Best topic: '%s' (score=%.2f)", best["topic"], best["score"])
        return best

    # ── Private: data sources ──────────────────────────────────────────

    def _fetch_google_trends(self) -> list[dict[str, Any]]:
        """Parse the Google Trends RSS feed for sports-related items."""
        resp = self._session.get(self._GOOGLE_TRENDS_RSS, timeout=10)
        resp.raise_for_status()

        root = ElementTree.fromstring(resp.text)
        items = root.findall(".//item")

        topics: list[dict[str, Any]] = []
        for item in items:
            title_el = item.find("title")
            if title_el is None or title_el.text is None:
                continue
            title = title_el.text.strip()

            # Keep only brain-rot related trends.
            if not self._is_brainrot_related(title):
                continue

            pub_date = self._parse_pub_date(item.find("pubDate"))

            # Approximate traffic from ht:approxTraffic if present.
            traffic_el = item.find(
                "{https://trends.google.com/trending/rss}approxTraffic"
            )
            traffic = self._parse_traffic(traffic_el)

            topics.append(
                {
                    "topic": title,
                    "score": 0.0,  # filled later
                    "context": f"Trending on Google with ~{traffic:,}+ searches.",
                    "key_facts": [f"Google Trends traffic: ~{traffic:,}+"],
                    "hashtags": self._auto_hashtags(title),
                    "_source": "google_trends",
                    "_recency_ts": pub_date,
                    "_volume_signal": min(traffic / 500_000, 1.0),
                    "_competition_signal": 0.5,
                    "_hook_signal": self._hook_potential(title),
                }
            )
        return topics

    def _fetch_youtube_suggestions(self) -> list[dict[str, Any]]:
        """Fetch YouTube autocomplete suggestions for football queries."""
        seed_queries = [
            "skibidi toilet",
            "minecraft parkour satisfying",
            "only in ohio memes",
            "grimace shake trend",
            "sigma male grindset",
        ]
        topics: list[dict[str, Any]] = []

        for query in seed_queries:
            try:
                params = {
                    "client": "youtube",
                    "ds": "yt",
                    "q": query,
                    "hl": "en",
                    "gl": "US",
                }
                resp = self._session.get(
                    self._YT_SUGGEST_URL, params=params, timeout=8
                )
                resp.raise_for_status()

                # Response is JSONP — strip the callback wrapper.
                text = resp.text
                start = text.index("(") + 1
                end = text.rindex(")")
                import json

                data = json.loads(text[start:end])

                suggestions: list[str] = []
                if isinstance(data, list) and len(data) > 1:
                    for item in data[1]:
                        if isinstance(item, list) and item:
                            suggestions.append(str(item[0]))

                for suggestion in suggestions[:3]:
                    if not self._is_brainrot_related(suggestion):
                        continue
                    topics.append(
                        {
                            "topic": suggestion.title(),
                            "score": 0.0,
                            "context": (
                                "Trending YouTube search suggestion — "
                                "high viewer intent."
                            ),
                            "key_facts": [
                                f"YouTube autocomplete for '{query}'",
                            ],
                            "hashtags": self._auto_hashtags(suggestion),
                            "_source": "youtube_suggestions",
                            "_recency_ts": datetime.now(timezone.utc),
                            "_volume_signal": 0.6,
                            "_competition_signal": 0.4,
                            "_hook_signal": self._hook_potential(suggestion),
                        }
                    )
                # Be polite to the API.
                time.sleep(0.3)
            except Exception:
                logger.debug(
                    "YouTube suggestion query '%s' failed.", query, exc_info=True
                )
                continue

        return topics

    def _fetch_reddit_soccer(self) -> list[dict[str, Any]]:
        """Fetch hot posts from Reddit r/soccer using the public JSON API."""
        params = {"limit": 25, "raw_json": 1}
        resp = self._session.get(self._REDDIT_URL, params=params, timeout=10)
        resp.raise_for_status()

        data = resp.json()
        posts = data.get("data", {}).get("children", [])

        topics: list[dict[str, Any]] = []
        for post in posts:
            pdata = post.get("data", {})
            title: str = pdata.get("title", "")
            score_val: int = pdata.get("score", 0)
            created_utc: float = pdata.get("created_utc", 0)
            num_comments: int = pdata.get("num_comments", 0)

            # Skip stickied / mod posts.
            if pdata.get("stickied"):
                continue

            # Require minimum engagement.
            if score_val < 100:
                continue

            created_dt = datetime.fromtimestamp(created_utc, tz=timezone.utc)

            topics.append(
                {
                    "topic": self._clean_reddit_title(title),
                    "score": 0.0,
                    "context": (
                        f"Hot on r/soccer — {score_val:,} upvotes, "
                        f"{num_comments:,} comments."
                    ),
                    "key_facts": [
                        f"Reddit score: {score_val:,}",
                        f"Comments: {num_comments:,}",
                    ],
                    "hashtags": self._auto_hashtags(title),
                    "_source": "reddit",
                    "_recency_ts": created_dt,
                    "_volume_signal": min(score_val / 10_000, 1.0),
                    "_competition_signal": 0.35,
                    "_hook_signal": self._hook_potential(title),
                }
            )

        return topics

    # ── Private: scoring ───────────────────────────────────────────────

    def _compute_score(self, topic: dict[str, Any]) -> float:
        """Return a composite score in [0, 1] for a candidate topic."""
        recency = self._recency_score(topic.get("_recency_ts"))
        volume = topic.get("_volume_signal", 0.5)
        competition = 1.0 - topic.get("_competition_signal", 0.5)  # lower = better
        hook = topic.get("_hook_signal", 0.5)

        composite = (
            self._W_RECENCY * recency
            + self._W_VOLUME * volume
            + self._W_COMPETITION * competition
            + self._W_HOOK * hook
        )
        return round(min(max(composite, 0.0), 1.0), 4)

    @staticmethod
    def _recency_score(ts: datetime | None) -> float:
        """Map a timestamp to a 0-1 recency score (1 = just now)."""
        if ts is None:
            return 0.3  # unknown recency → neutral-ish
        age_hours = (
            datetime.now(timezone.utc) - ts
        ).total_seconds() / 3600.0
        if age_hours < 1:
            return 1.0
        if age_hours < 6:
            return 0.9
        if age_hours < 24:
            return 0.7
        if age_hours < 72:
            return 0.5
        return 0.2

    # ── Private: utilities ─────────────────────────────────────────────

    def _is_brainrot_related(self, text: str) -> bool:
        """Return *True* if *text* contains any brain rot keyword."""
        lowered = text.lower()
        return any(kw in lowered for kw in self._BRAINROT_KEYWORDS)

    @staticmethod
    def _hook_potential(text: str) -> float:
        """Heuristic 0-1 score for how 'hook-worthy' a headline is."""
        score = 0.4  # baseline
        lowered = text.lower()

        # Emotional / curiosity triggers.
        triggers = [
            "shock", "record", "break", "first", "ever", "never",
            "insane", "unbelievable", "historic", "dramatic", "last-minute",
            "incredible", "controversy", "upset", "stunning", "crazy",
            "secret", "revealed", "banned",
        ]
        for t in triggers:
            if t in lowered:
                score += 0.1

        # Numbers in headlines tend to perform well.
        if any(c.isdigit() for c in text):
            score += 0.05

        # Question marks imply curiosity gap.
        if "?" in text:
            score += 0.05

        return min(score, 1.0)

    @staticmethod
    def _auto_hashtags(text: str) -> list[str]:
        """Generate 5 relevant hashtags from a topic string."""
        base_tags = ["#Football", "#Soccer"]
        words = text.split()

        # Extract capitalised proper nouns as potential hashtags.
        name_tags = [
            f"#{w.strip('.,!?()[]')}"
            for w in words
            if w[0:1].isupper() and len(w) > 2
        ][:3]

        tags = list(dict.fromkeys(base_tags + name_tags))  # dedupe, keep order
        # Pad to 5 with generic popular tags.
        filler = ["#Shorts", "#FootballShorts", "#SoccerTikTok", "#Viral"]
        for f in filler:
            if len(tags) >= 5:
                break
            if f not in tags:
                tags.append(f)

        return tags[:5]

    @staticmethod
    def _parse_pub_date(element: ElementTree.Element | None) -> datetime:
        """Best-effort parse of an RSS <pubDate> element."""
        if element is None or element.text is None:
            return datetime.now(timezone.utc)
        try:
            from email.utils import parsedate_to_datetime

            return parsedate_to_datetime(element.text)
        except Exception:
            return datetime.now(timezone.utc)

    @staticmethod
    def _parse_traffic(element: ElementTree.Element | None) -> int:
        """Extract an integer traffic estimate from Google Trends."""
        if element is None or element.text is None:
            return 10_000
        raw = element.text.replace(",", "").replace("+", "").strip()
        try:
            return int(raw)
        except ValueError:
            return 10_000

    @staticmethod
    def _clean_reddit_title(title: str) -> str:
        """Tidy up Reddit post titles for reuse as topic names."""
        # Strip common Reddit flair tags like [OC], [Highlight], etc.
        import re

        title = re.sub(r"\[.*?]", "", title).strip()
        # Capitalise nicely.
        if title:
            title = title[0].upper() + title[1:]
        return title


# ── Quick smoke test ───────────────────────────────────────────────────────
if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    researcher = TrendResearcher()
    for topic in researcher.research_trends():
        print(f"[{topic['score']:.2f}] {topic['topic']}")
        print(f"       {topic['context']}")
        print(f"       facts: {topic['key_facts']}")
        print(f"       tags:  {topic['hashtags']}")
        print()
