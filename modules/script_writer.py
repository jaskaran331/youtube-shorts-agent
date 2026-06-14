"""
script_writer.py — Gemini-Powered YouTube Shorts Script Generator
=================================================================

Uses Google Gemini LLM to generate factual, engaging, non-repetitive
scripts for YouTube Shorts. The LLM researches the topic and produces
a structured script with real information.

Falls back to template-based generation if Gemini is unavailable.
"""

from __future__ import annotations

import json
import logging
import random
import sys
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Path bootstrap
# ---------------------------------------------------------------------------
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import Config  # noqa: E402

logger = logging.getLogger(__name__)

# ── Constants ──────────────────────────────────────────────────────────────
_WPS = 2.5  # words per second for voiceover
_MIN_DURATION = 30
_MAX_DURATION = 55
_MIN_WORDS = int(_MIN_DURATION * _WPS)
_MAX_WORDS = int(_MAX_DURATION * _WPS)

# ── Gemini system prompt ───────────────────────────────────────────────────
_GEMINI_SYSTEM_PROMPT = """You are an unhinged, highly creative AI Director for a "Brain Rot" YouTube channel.
Your job is to generate visually absurd, colorful, and hyperactive search queries.
These queries will be fed directly into DuckDuckGo Images.

RULES:
1. You must generate exactly 5 image search queries.
2. Each query should be short (3-6 words) and highly likely to return a chaotic, brain rot meme image (e.g. "skibidi toilet neon", "sigma gigachad meme", "shrek glowing eyes", "minecraft funny glitch").
3. The queries should loosely tell a continuous, absurd story based on the topic.
4. You MUST respond with ONLY valid JSON — no markdown, no explanations."""

_GEMINI_USER_PROMPT_TEMPLATE = """Generate 5 image search queries for a brain rot cartoon about: {topic}

Additional context: {context}

Return ONLY valid JSON in this exact format:
{{
    "scenes": [
        "query 1...",
        "query 2...",
        "query 3...",
        "query 4...",
        "query 5..."
    ]
}}"""


class ScriptWriter:
    """Generates structured, voiceover-ready scripts for football Shorts.

    Uses Google Gemini as the primary engine for intelligent, factual
    script generation. Falls back to template-based generation when
    Gemini is unavailable.

    Parameters
    ----------
    config : Config, optional
        Application configuration.
    """

    def __init__(self, config: Config | None = None) -> None:
        self.config = config or Config()
        self._gemini_client = None
        self._gemini_model = None
        self._init_gemini()
        logger.info("ScriptWriter initialised (engine=%s).",
                     "gemini" if self._gemini_model else "template")

    def _init_gemini(self) -> None:
        """Initialize Google Gemini client if API key is available."""
        api_key = getattr(Config, "GEMINI_API_KEY", "")
        if not api_key:
            logger.warning("No Gemini API key found — using template fallback.")
            return

        try:
            from google import genai
            self._gemini_client = genai.Client(api_key=api_key)
            self._gemini_model = "gemini-2.5-flash"
            logger.info("Gemini client initialised successfully (model=%s).", self._gemini_model)
        except Exception as exc:
            logger.warning("Failed to initialise Gemini: %s", exc)
            self._gemini_client = None
            self._gemini_model = None

    # ── Public API ─────────────────────────────────────────────────────

    def generate_script(self, topic_data: dict[str, Any]) -> dict[str, Any]:
        """Generate a complete Shorts script from a topic dict.

        Parameters
        ----------
        topic_data : dict
            Must include ``"topic"`` (str). Optional keys:
            ``"key_facts"`` (list[str]), ``"context"`` (str).

        Returns
        -------
        dict
            Keys: ``scenes`` (list of 5 strings).
        """
        topic: str = topic_data.get("topic", "Football")
        key_facts: list[str] = topic_data.get("key_facts", [])
        context: str = topic_data.get("context", "")

        # Try Gemini first
        if self._gemini_client:
            try:
                script = self._generate_with_gemini(topic, key_facts, context)
                if script and self._validate_script(script):
                    logger.info(
                        "Gemini script generated — %d scenes.",
                        len(script.get("scenes", []))
                    )
                    return script
                else:
                    logger.warning("Gemini returned invalid script, falling back.")
            except Exception:
                logger.error("Gemini script generation failed.", exc_info=True)

        # Fallback to template-based generation
        logger.info("Using template-based script generation.")
        return self._fallback_script(topic_data)

    # ── Gemini generation ──────────────────────────────────────────────

    def _generate_with_gemini(
        self, topic: str, key_facts: list[str], context: str
    ) -> dict[str, Any] | None:
        """Call Gemini to generate a script. Retries with fallback model."""
        from google import genai
        from google.genai import types
        import time as _time

        prompt = _GEMINI_USER_PROMPT_TEMPLATE.format(
            topic=topic,
            context=context or f"This is about: {topic}",
            key_facts=", ".join(key_facts) if key_facts else "Research and include real facts",
        )

        from datetime import datetime as _dt
        system_prompt = _GEMINI_SYSTEM_PROMPT.format(today_date=_dt.now().strftime("%B %d, %Y"))

        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.9,
            max_output_tokens=2048,
        )

        # Try models in order: 2.5-flash → (retry) → 2.0-flash
        models_to_try = ["gemini-2.5-flash", "gemini-2.5-flash", "gemini-2.0-flash"]
        response = None

        for i, model_name in enumerate(models_to_try):
            try:
                logger.info("Trying Gemini model: %s (attempt %d)", model_name, i + 1)
                response = self._gemini_client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=config,
                )
                if response and response.text:
                    logger.info("Gemini %s succeeded.", model_name)
                    break
            except Exception as e:
                logger.warning("Gemini %s failed: %s", model_name, str(e)[:100])
                if i < len(models_to_try) - 1:
                    _time.sleep(3)  # Wait before retry
                continue

        if not response or not response.text:
            logger.warning("All Gemini models failed.")
            return None

        # Parse the JSON response
        raw_text = response.text.strip() if response.text else ""
        logger.debug("Gemini raw response (first 500 chars): %s", raw_text[:500])

        if not raw_text:
            logger.warning("Gemini returned empty response.")
            return None

        # Robust JSON extraction — handle markdown fences, thinking, etc.
        import re

        # Try to find JSON object in the response
        json_text = raw_text

        # Remove markdown code fences
        json_text = re.sub(r'^```(?:json)?\s*\n?', '', json_text)
        json_text = re.sub(r'\n?```\s*$', '', json_text)

        # If there's a JSON object embedded, extract it
        json_match = re.search(r'\{[\s\S]*\}', json_text)
        if json_match:
            json_text = json_match.group(0)

        try:
            data = json.loads(json_text)
        except json.JSONDecodeError as e:
            logger.warning("JSON parse failed: %s. Raw text: %s", e, json_text[:300])
            return None

        scenes = data.get("scenes", [])
        if not scenes:
            logger.warning("No scenes found in Gemini response.")
            return None

        return {
            "scenes": scenes
        }

    def _validate_script(self, script: dict[str, Any]) -> bool:
        """Validate that the generated script has scenes."""
        if not isinstance(script, dict):
            return False

        if "scenes" not in script or not isinstance(script["scenes"], list):
            logger.warning("Validation failed: missing 'scenes' list.")
            return False

        if len(script["scenes"]) < 3:
            logger.warning("Validation failed: not enough scenes (minimum 3).")
            return False

        return True

    # ── Fallback template-based generation ─────────────────────────────

    @staticmethod
    def _fallback_script(topic_data: dict[str, Any]) -> dict[str, Any]:
        """Return a template-based script when Gemini is unavailable."""
        topic = topic_data.get("topic", "Brain Rot")
        
        scenes = [
            f"{topic} meme funny",
            f"{topic} glitch chaotic",
            f"{topic} 3d cartoon",
            f"{topic} neon bright",
            f"{topic} brain rot"
        ]

        return {
            "scenes": scenes
        }


# ── Quick smoke test ───────────────────────────────────────────────────────
if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)

    sample_topic = {
        "topic": "Top 3 Best Goals in World Cup 2026 Opening Day",
        "score": 0.92,
        "context": "The 2026 FIFA World Cup opened with incredible action",
        "key_facts": [
            "Mexico beat South Africa 2-1 in the opening match",
        ],
        "hashtags": ["#WorldCup2026", "#Football"],
    }

    writer = ScriptWriter()
    script = writer.generate_script(sample_topic)

    print("=" * 60)
    print("HOOK:", script["hook"])
    print("-" * 60)
    for line in script["body_lines"]:
        print(f"  {line}")
    print("-" * 60)
    print("CTA:", script["cta"])
    print("=" * 60)
    print(f"Duration: ~{script['estimated_duration_seconds']}s")
    print(f"Full text word count: {len(script['full_text'].split())}")
