"""
metadata_generator.py — YouTube Algorithm-Optimised Metadata Generator

Produces upload-ready metadata for YouTube Shorts: titles with
emotional triggers and trending keywords, SEO-rich descriptions with
natural keyword placement, a curated tag list mixing broad and niche
terms, and platform-appropriate hashtags.
"""

from __future__ import annotations

import logging
import random
import re
import sys
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Path bootstrap
# ---------------------------------------------------------------------------
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import Config  # noqa: E402

logger = logging.getLogger(__name__)


# ── Title formula templates ────────────────────────────────────────────────
# Each template uses ``{keyword}`` and optional ``{emoji}`` placeholders.

TITLE_TEMPLATES: list[str] = [
    "Only SIGMAS Know This... {emoji}",
    "The Truth About {keyword} {emoji}",
    "{keyword} is Peak Brain Rot {emoji}",
    "Why Nobody Talks About {keyword} {emoji}",
    "{keyword} Just Broke the Internet {emoji}",
    "This {keyword} Moment Is INSANE {emoji}",
    "Level 100 GYAT {keyword} {emoji}",
    "{keyword} — The Story No One Tells {emoji}",
    "How {keyword} Shocked Ohio {emoji}",
    "Is {keyword} the Ultimate Sigma? {emoji}",
    "{keyword} Facts That Will Break Your Mind {emoji}",
    "The REAL Reason Behind {keyword} {emoji}",
]

# Emoji palette — chaotic brain rot themed.
TITLE_EMOJIS: list[str] = [
    "💀", "😭", "🔥", "🚽", "🗣️", "🗿", "🤓", "👀", "👽", "🧊",
]

# ── Broad and niche tag pools ─────────────────────────────────────────────

BROAD_TAGS: list[str] = [
    "brainrot",
    "sigma",
    "skibidi",
    "shorts",
    "rizz",
    "ohio",
    "minecraft",
    "gta5",
    "funny",
    "meme",
    "tiktok",
    "viral",
]

NICHE_TAG_MAP: dict[str, list[str]] = {
    "skibidi": ["SkibidiToilet", "Skibidi", "DaFuqBoom", "DomDomYesYes"],
    "sigma": ["SigmaMale", "SigmaGrindset", "PatrickBateman", "Mewing"],
    "ohio": ["OnlyInOhio", "OhioMemes", "OhioFinalBoss"],
    "grimace": ["GrimaceShake", "McDonaldsTrend", "GrimaceIncident"],
    "minecraft": ["MinecraftParkour", "SatisfyingMinecraft", "MCShorts"],
    "satisfying": ["SatisfyingVideo", "OddlySatisfying", "Slime", "KineticSand"],
}

# ── Description building blocks ────────────────────────────────────────────

DESC_INTRO_TEMPLATES: list[str] = [
    "{keyword} is taking the football world by storm.",
    "Everything you need to know about {keyword} in under a minute.",
    "The most important {keyword} facts, explained fast.",
    "{keyword} — the story everyone's talking about right now.",
    "Here's why {keyword} is trending everywhere today.",
]

DESC_BODY_TEMPLATES: list[str] = [
    (
        "In this Short, we break down the key details behind {keyword}. "
        "From the latest stats to the insider stories, this is "
        "your quick-fire guide to what really happened."
    ),
    (
        "Football never stops surprising us, and {keyword} is proof. "
        "We've pulled together the most jaw-dropping facts so you "
        "can stay ahead of the game."
    ),
    (
        "Whether you're a die-hard fan or a casual viewer, {keyword} "
        "is a moment you can't afford to miss. Watch until the end "
        "for the most shocking reveal."
    ),
]

DESC_CTA_TEMPLATES: list[str] = [
    (
        "🔔 Subscribe and hit the bell so you never miss a daily "
        "football Short! Like, comment, and share with your "
        "football crew."
    ),
    (
        "👉 Hit Subscribe for daily football facts, transfer news, "
        "and viral moments. Drop a comment with your thoughts!"
    ),
    (
        "⚽ New football Shorts EVERY day — Subscribe now and join "
        "the community. Leave a 🔥 in the comments!"
    ),
]


class MetadataGenerator:
    """Generates YouTube upload metadata optimised for the algorithm.

    Parameters
    ----------
    config : Config, optional
        Application configuration.  Falls back to ``Config()`` when
        *None*.
    """

    _MAX_TITLE_LEN = 60
    _DESC_MIN_WORDS = 150
    _DESC_MAX_WORDS = 200
    _NUM_TAGS = 20
    _NUM_HASHTAGS = 5

    def __init__(self, config: Config | None = None) -> None:
        self.config = config or Config()
        logger.info("MetadataGenerator initialised.")

    # ── Public API ─────────────────────────────────────────────────────

    def generate(
        self,
        topic_data: dict[str, Any],
        script: dict[str, Any],
    ) -> dict[str, Any]:
        """Produce complete upload metadata.

        Parameters
        ----------
        topic_data : dict
            The topic dict from ``TrendResearcher``.
        script : dict
            The script dict from ``ScriptWriter``.

        Returns
        -------
        dict
            Keys: ``title``, ``description``, ``tags``, ``category_id``,
            ``hashtags``, ``privacy_status``, ``made_for_kids``.
        """
        try:
            topic: str = topic_data.get("topic", "Football")
            key_facts: list[str] = topic_data.get("key_facts", [])
            source_hashtags: list[str] = topic_data.get("hashtags", [])
            hook: str = script.get("hook", "")

            keyword = self._extract_keyword(topic)

            title = self._build_title(keyword)
            description = self._build_description(
                keyword, key_facts, source_hashtags, hook
            )
            tags = self._build_tags(keyword, topic, source_hashtags)
            hashtags = self._build_hashtags(keyword, source_hashtags)

            metadata: dict[str, Any] = {
                "title": title,
                "description": description,
                "tags": tags,
                "category_id": "17",  # Sports
                "hashtags": hashtags,
                "privacy_status": "public",
                "made_for_kids": False,
            }

            logger.info(
                "Metadata generated — title: '%s' (%d chars), %d tags.",
                title,
                len(title),
                len(tags),
            )
            return metadata

        except Exception:
            logger.error("Metadata generation failed.", exc_info=True)
            return self._fallback_metadata(topic_data)

    # ── Private: title ─────────────────────────────────────────────────

    def _build_title(self, keyword: str) -> str:
        """Build a title under 60 characters using a formula template."""
        emoji = random.choice(TITLE_EMOJIS)

        # Try each template until one fits the length constraint.
        templates = random.sample(TITLE_TEMPLATES, len(TITLE_TEMPLATES))
        for template in templates:
            candidate = template.format(keyword=keyword, emoji=emoji)
            if len(candidate) <= self._MAX_TITLE_LEN:
                return candidate

        # If none fit, use a minimal format.
        fallback = f"{keyword} {emoji}"
        return fallback[: self._MAX_TITLE_LEN]

    # ── Private: description ───────────────────────────────────────────

    def _build_description(
        self,
        keyword: str,
        key_facts: list[str],
        hashtags: list[str],
        hook: str,
    ) -> str:
        """Build an SEO-rich description (150-200 words).

        Structure:
        1. Intro sentence with keyword up front.
        2. Body paragraph with long-tail keywords.
        3. Key facts as bullets.
        4. Subscribe CTA.
        5. Hashtags block.
        """
        parts: list[str] = []

        # 1 — Intro (keyword in first sentence).
        intro = random.choice(DESC_INTRO_TEMPLATES).format(keyword=keyword)
        parts.append(intro)

        # 2 — Body paragraph.
        body = random.choice(DESC_BODY_TEMPLATES).format(keyword=keyword)
        parts.append(body)

        # 3 — Key facts as bullet points.
        if key_facts:
            facts_block = "\n".join(f"✅ {fact}" for fact in key_facts[:5])
            parts.append(facts_block)

        # 4 — CTA.
        cta = random.choice(DESC_CTA_TEMPLATES)
        parts.append(cta)

        # 5 — Long-tail keyword line.
        long_tail = self._long_tail_line(keyword)
        if long_tail:
            parts.append(long_tail)

        # 6 — Hashtags at end.
        tag_line = " ".join(self._ensure_hash(h) for h in hashtags[:5])
        if tag_line:
            parts.append(tag_line)

        description = "\n\n".join(parts)

        # Trim or pad to target word range.
        description = self._fit_word_count(
            description, self._DESC_MIN_WORDS, self._DESC_MAX_WORDS, keyword
        )

        return description

    # ── Private: tags ──────────────────────────────────────────────────

    def _build_tags(
        self,
        keyword: str,
        topic: str,
        source_hashtags: list[str],
    ) -> list[str]:
        """Build a list of 20 tags (mix of broad + niche)."""
        tags: list[str] = []

        # Start with the keyword itself.
        tags.append(keyword.lower().replace(" ", ""))

        # Add broad tags.
        tags.extend(random.sample(BROAD_TAGS, min(8, len(BROAD_TAGS))))

        # Add niche tags based on keyword / topic content.
        lowered = (keyword + " " + topic).lower()
        for trigger, niche_tags in NICHE_TAG_MAP.items():
            if trigger in lowered:
                tags.extend(niche_tags)

        # Add cleaned source hashtags.
        for h in source_hashtags:
            tag = h.lstrip("#").strip()
            if tag:
                tags.append(tag)

        # Extract individual proper nouns from the topic.
        for word in topic.split():
            cleaned = re.sub(r"[^a-zA-Z0-9]", "", word)
            if cleaned and cleaned[0].isupper() and len(cleaned) > 2:
                tags.append(cleaned)

        # Deduplicate (case-insensitive), preserve order.
        seen: set[str] = set()
        unique_tags: list[str] = []
        for t in tags:
            key = t.lower()
            if key not in seen:
                seen.add(key)
                unique_tags.append(t)

        # Pad or trim to exactly _NUM_TAGS.
        filler = [
            "footballfacts", "soccerfans", "matchday", "golazo",
            "footballlife", "footy", "soccergoals", "footballnews",
            "pitchside", "kickoff",
        ]
        for f in filler:
            if len(unique_tags) >= self._NUM_TAGS:
                break
            if f.lower() not in seen:
                unique_tags.append(f)
                seen.add(f.lower())

        return unique_tags[: self._NUM_TAGS]

    # ── Private: hashtags ──────────────────────────────────────────────

    def _build_hashtags(
        self,
        keyword: str,
        source_hashtags: list[str],
    ) -> list[str]:
        """Return exactly 5 trending hashtags."""
        pool: list[str] = []

        # Source hashtags first.
        for h in source_hashtags:
            pool.append(self._ensure_hash(h))

        # Derive from keyword.
        kw_tag = "#" + re.sub(r"[^a-zA-Z0-9]", "", keyword)
        if kw_tag not in pool:
            pool.append(kw_tag)

        # Niche additions.
        lowered = keyword.lower()
        for trigger, niche_tags in NICHE_TAG_MAP.items():
            if trigger in lowered:
                for nt in niche_tags:
                    pool.append(self._ensure_hash(nt))

        # Always include base tags.
        base = ["#Football", "#Shorts", "#Soccer"]
        for b in base:
            if b not in pool:
                pool.append(b)

        # Deduplicate.
        seen: set[str] = set()
        unique: list[str] = []
        for h in pool:
            key = h.lower()
            if key not in seen:
                seen.add(key)
                unique.append(h)

        return unique[: self._NUM_HASHTAGS]

    # ── Private: utilities ─────────────────────────────────────────────

    @staticmethod
    def _extract_keyword(topic: str) -> str:
        """Pull the core keyword phrase from a topic string.

        Attempts to trim leading filler words and keep the string
        under ~30 chars for title compatibility.
        """
        # Remove common leading patterns.
        cleaned = re.sub(
            r"^(the |why |how |what |this |top \d+ |is )",
            "",
            topic,
            flags=re.IGNORECASE,
        ).strip()

        # Cap length for title templates.
        if len(cleaned) > 30:
            words = cleaned.split()
            cleaned = " ".join(words[:5])
            if len(cleaned) > 30:
                cleaned = cleaned[:27] + "…"

        return cleaned or topic[:30]

    @staticmethod
    def _ensure_hash(tag: str) -> str:
        """Make sure a tag string starts with ``#``."""
        tag = tag.strip()
        return tag if tag.startswith("#") else f"#{tag}"

    @staticmethod
    def _long_tail_line(keyword: str) -> str:
        """Generate a line of long-tail keyword variations."""
        variations = [
            f"{keyword} highlights",
            f"{keyword} explained",
            f"best of {keyword}",
            f"{keyword} reaction",
            f"{keyword} analysis",
        ]
        random.shuffle(variations)
        return "🔎 " + " | ".join(variations[:3])

    @staticmethod
    def _fit_word_count(
        text: str,
        min_words: int,
        max_words: int,
        keyword: str,
    ) -> str:
        """Adjust description to fall within the target word range."""
        words = text.split()
        current = len(words)

        if current < min_words:
            # Pad with additional SEO-friendly sentences.
            padding_sentences = [
                f"Stay up to date with the latest {keyword} news and updates.",
                "We cover football from every angle — transfers, tactics, and trending moments.",
                "New Shorts drop daily, so make sure you're subscribed.",
                f"Don't miss out on the biggest {keyword} stories.",
                "Join our community of football fans from around the world.",
                "Like and share this Short if you found it interesting!",
                f"Everything about {keyword} that you need to know, right here.",
            ]
            while len(words) < min_words and padding_sentences:
                words.append(padding_sentences.pop(0))

            text = " ".join(words)

        elif current > max_words:
            text = " ".join(words[:max_words])
            # Re-append hashtag line if it was cut.
            if "#" not in text.split("\n")[-1]:
                text += f"\n\n#Football #Shorts #{keyword.replace(' ', '')}"

        return text

    # ── Fallback ───────────────────────────────────────────────────────

    @staticmethod
    def _fallback_metadata(topic_data: dict[str, Any]) -> dict[str, Any]:
        """Return safe default metadata when generation fails."""
        topic = topic_data.get("topic", "Football")[:25]
        return {
            "title": f"{topic} — Must Watch ⚽🔥",
            "description": (
                f"{topic} is making headlines in the football world. "
                "Watch this Short for the full breakdown.\n\n"
                "🔔 Subscribe for daily football Shorts!\n\n"
                "#Football #Soccer #Shorts #Viral #Sports"
            ),
            "tags": [
                "football", "soccer", "shorts", "viral", "sports",
                "trending", "footballshorts", "soccershorts",
                "footballfacts", "fyp", "footballnews", "golazo",
                "matchday", "soccerfans", "pitchside", "kickoff",
                "footy", "footballlife", "soccergoals", "footballtiktok",
            ],
            "category_id": "17",
            "hashtags": [
            "#BrainRot",
            "#Skibidi",
            "#Shorts",
            "#BrainRotShorts",
            "#SigmaGrindset",
        ],
            "privacy_status": "public",
            "made_for_kids": False,
        }


# ── Quick smoke test ───────────────────────────────────────────────────────
if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)

    sample_topic = {
        "topic": "World Cup 2026 Expansion to 48 Teams",
        "score": 0.88,
        "context": "FIFA officially expands the World Cup to 48 teams.",
        "key_facts": [
            "48 teams instead of 32",
            "Hosted in USA, Mexico, and Canada",
            "New group stage format with 12 groups",
            "More qualification spots for every confederation",
        ],
        "hashtags": ["#WorldCup2026", "#FIFA", "#Football", "#Soccer", "#USA2026"],
    }

    sample_script = {
        "hook": "Nobody talks about World Cup 2026…",
        "body_lines": [
            "FIFA just changed the World Cup forever.",
            "48 teams. 12 groups. 3 host nations.",
        ],
        "cliffhanger": "But here's what no one is telling you…",
        "cta": "Follow for daily football facts ⚽",
        "full_text": "...",
        "estimated_duration_seconds": 42,
    }

    gen = MetadataGenerator()
    meta = gen.generate(sample_topic, sample_script)

    print("=" * 60)
    print("TITLE:", meta["title"])
    print("TAGS:", meta["tags"])
    print("HASHTAGS:", meta["hashtags"])
    print("CATEGORY:", meta["category_id"])
    print("PRIVACY:", meta["privacy_status"])
    print("KIDS:", meta["made_for_kids"])
    print("-" * 60)
    print("DESCRIPTION:")
    print(meta["description"])
    print("=" * 60)
