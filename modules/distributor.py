"""
Distributor Module
==================

Cross-posts uploaded YouTube Shorts to social platforms:
- **Reddit** – submits link posts to football-related subreddits via PRAW.
- **Telegram** – placeholder for future Telegram bot integration.

The module degrades gracefully: if Reddit credentials are missing the Reddit
step is skipped; if Telegram is not configured it is skipped with an info log.

Usage:
    distributor = Distributor()
    result = distributor.distribute(
        video_url="https://www.youtube.com/shorts/abc123",
        title="Messi's Incredible Free Kick",
        topic="free_kicks",
    )
"""

import sys
import time
import logging
from pathlib import Path
from typing import Optional

# Ensure parent directory is on path for config imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import Config

logger = logging.getLogger(__name__)

# Subreddits targeted for football short-form content
_TARGET_SUBREDDITS: list[str] = [
    "soccer",
    "football",
    "PremierLeague",
    "footballhighlights",
]

# Delay between successive Reddit posts to respect rate limits (seconds)
_REDDIT_POST_DELAY: float = 10.0


class Distributor:
    """Distributes YouTube Shorts to Reddit and Telegram.

    The class checks for required credentials at call-time and silently
    skips any platform whose credentials are unavailable.
    """

    def __init__(self) -> None:
        self._reddit = None
        self._reddit_available: bool = False
        self._telegram_available: bool = False

        self._init_reddit()
        self._init_telegram()

    # ------------------------------------------------------------------
    # Initialisation helpers
    # ------------------------------------------------------------------

    def _init_reddit(self) -> None:
        """Attempt to initialise a PRAW Reddit instance.

        If any required credential is missing or PRAW is not installed the
        Reddit pathway is disabled with a warning.
        """
        try:
            client_id = getattr(Config, "REDDIT_CLIENT_ID", None)
            client_secret = getattr(Config, "REDDIT_CLIENT_SECRET", None)
            username = getattr(Config, "REDDIT_USERNAME", None)
            password = getattr(Config, "REDDIT_PASSWORD", None)
            user_agent = getattr(
                Config,
                "REDDIT_USER_AGENT",
                "YTShortsFootballBot/1.0",
            )

            if not all([client_id, client_secret, username, password]):
                logger.warning(
                    "Reddit credentials incomplete – Reddit distribution disabled."
                )
                return

            import praw  # noqa: E402 – deferred import for graceful degradation

            self._reddit = praw.Reddit(
                client_id=client_id,
                client_secret=client_secret,
                username=username,
                password=password,
                user_agent=user_agent,
            )
            self._reddit_available = True
            logger.info("Reddit client initialised for u/%s.", username)

        except ImportError:
            logger.warning("praw is not installed – Reddit distribution disabled.")
        except Exception as exc:
            logger.error("Failed to initialise Reddit client: %s", exc)

    def _init_telegram(self) -> None:
        """Check whether Telegram credentials are present.

        Currently a placeholder; always sets ``_telegram_available = False``.
        """
        telegram_token = getattr(Config, "TELEGRAM_BOT_TOKEN", None)
        telegram_chat = getattr(Config, "TELEGRAM_CHAT_ID", None)

        if telegram_token and telegram_chat:
            # Future: initialise Telegram bot here
            self._telegram_available = True
            logger.info("Telegram bot credentials found (integration pending).")
        else:
            logger.info(
                "Telegram credentials not configured – Telegram distribution disabled."
            )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def distribute(self, video_url: str, title: str, topic: str) -> dict:
        """Distribute a video link across all configured social platforms.

        Args:
            video_url: Full YouTube URL of the uploaded Short.
            title: Human-readable video title.
            topic: Content topic used to tailor post titles per subreddit.

        Returns:
            dict: ``{"reddit_posts": [str], "telegram_sent": bool}``
                  where ``reddit_posts`` is a list of submission URLs
                  (empty list if Reddit was skipped) and ``telegram_sent``
                  indicates whether the Telegram post succeeded.
        """
        result: dict = {
            "reddit_posts": [],
            "telegram_sent": False,
        }

        # --- Reddit ---
        if self._reddit_available:
            logger.info("Distributing to Reddit (%d subreddits).", len(_TARGET_SUBREDDITS))
            for subreddit in _TARGET_SUBREDDITS:
                formatted_title = self._format_reddit_title(subreddit, title, topic)
                post_url = self._post_to_reddit(subreddit, formatted_title, video_url)
                if post_url:
                    result["reddit_posts"].append(post_url)
                # Respect Reddit rate limits between posts
                time.sleep(_REDDIT_POST_DELAY)
        else:
            logger.info("Skipping Reddit distribution (not configured).")

        # --- Telegram ---
        if self._telegram_available:
            result["telegram_sent"] = self._post_to_telegram(video_url, title)
        else:
            logger.info("Skipping Telegram distribution (not configured).")

        logger.info(
            "Distribution complete – Reddit: %d posts, Telegram: %s.",
            len(result["reddit_posts"]),
            result["telegram_sent"],
        )
        return result

    # ------------------------------------------------------------------
    # Reddit
    # ------------------------------------------------------------------

    def _post_to_reddit(self, subreddit: str, title: str, url: str) -> Optional[str]:
        """Submit a link post to a subreddit.

        Args:
            subreddit: Target subreddit name (without ``r/`` prefix).
            title: Post title.
            url: Link URL to submit.

        Returns:
            The full submission URL on success, or ``None`` on failure.
        """
        if self._reddit is None:
            return None

        try:
            sub = self._reddit.subreddit(subreddit)
            submission = sub.submit(title=title, url=url, resubmit=False)
            post_url = f"https://www.reddit.com{submission.permalink}"
            logger.info("Posted to r/%s: %s", subreddit, post_url)
            return post_url

        except Exception as exc:
            error_msg = str(exc).lower()

            # Handle Reddit rate-limiting (HTTP 429 or RATELIMIT error)
            if "ratelimit" in error_msg or "rate" in error_msg:
                logger.warning(
                    "Rate-limited on r/%s; skipping this subreddit for now.", subreddit
                )
            else:
                logger.error("Failed to post to r/%s: %s", subreddit, exc)

            return None

    @staticmethod
    def _format_reddit_title(subreddit: str, title: str, topic: str) -> str:
        """Create a subreddit-appropriate post title.

        Different communities have different norms; this helper adds a
        contextual prefix where appropriate.

        Args:
            subreddit: Target subreddit name.
            title: Base video title.
            topic: Content topic keyword.

        Returns:
            A formatted title string.
        """
        subreddit_lower = subreddit.lower()

        prefixes = {
            "soccer": "⚽ ",
            "football": "🔥 ",
            "premierleague": "🏴󠁧󠁢󠁥󠁮󠁧󠁿 PL | ",
            "footballhighlights": "📹 Highlights | ",
        }

        prefix = prefixes.get(subreddit_lower, "")
        return f"{prefix}{title}"

    # ------------------------------------------------------------------
    # Telegram (placeholder)
    # ------------------------------------------------------------------

    def _post_to_telegram(self, url: str, title: str) -> bool:
        """Post a video link to a Telegram channel.

        .. note::
            This is a **placeholder** implementation.  Full Telegram Bot API
            integration will be added in a future release.

        Args:
            url: YouTube video URL.
            title: Video title.

        Returns:
            ``False`` — Telegram integration is not yet implemented.
        """
        logger.info(
            "Telegram integration not yet implemented. "
            "Would have sent: '%s' → %s",
            title,
            url,
        )
        return False
