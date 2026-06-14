"""
Sheet Logger Module
===================

Logs upload metadata to a Google Sheet via gspread, with automatic
fallback to a local CSV file when Google Sheets credentials are
unavailable.

Sheet columns:
    Date | Topic | Title | YouTube URL | Status | Views (1hr) |
    Reddit Posts | Render Time (s)

Usage:
    logger = SheetLogger()
    logger.log_upload({
        "date": "2026-06-11",
        "topic": "free_kicks",
        "title": "Messi's Incredible Free Kick",
        "youtube_url": "https://www.youtube.com/shorts/abc123",
        "status": "uploaded",
        "views_at_1hr": 142,
        "reddit_posts": "https://reddit.com/r/soccer/...",
        "render_time": 45.3,
    })
"""

import sys
import csv
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

# Ensure parent directory is on path for config imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import Config

logger = logging.getLogger(__name__)

# Column headers used in both the Google Sheet and the CSV fallback
_HEADERS: list[str] = [
    "Date",
    "Topic",
    "Title",
    "YouTube URL",
    "Status",
    "Views (1hr)",
    "Reddit Posts",
    "Render Time (s)",
]

# Path to the local CSV fallback file
_CSV_FALLBACK_PATH = Path("output/upload_log.csv")


class SheetLogger:
    """Logs upload data to Google Sheets (primary) or local CSV (fallback).

    The constructor attempts to authenticate with Google Sheets using a
    service-account JSON key referenced by ``Config.GOOGLE_SHEETS_CREDS_PATH``.
    If authentication fails for any reason the logger transparently falls
    back to writing rows to ``output/upload_log.csv``.

    Attributes:
        _gc: Authenticated ``gspread.Client`` instance, or ``None``.
        _sheet_name: Name of the target Google Sheet.
        _use_sheets: Whether Google Sheets is available.
    """

    def __init__(self) -> None:
        self._gc = None
        self._sheet_name: str = getattr(Config, "SHEET_NAME", "YT Shorts Upload Log")
        self._use_sheets: bool = False

        self._authenticate()

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    def _authenticate(self) -> None:
        """Authenticate with Google Sheets using a service account.

        On failure the instance silently switches to CSV fallback mode.
        """
        creds_path = getattr(Config, "GOOGLE_SHEETS_CREDS_PATH", None)

        if not creds_path or not Path(creds_path).exists():
            logger.warning(
                "Google Sheets credentials not found at '%s'. "
                "Falling back to local CSV logging.",
                creds_path,
            )
            return

        try:
            import gspread  # noqa: E402 – deferred import

            self._gc = gspread.service_account(filename=str(creds_path))
            self._use_sheets = True
            logger.info("Authenticated with Google Sheets via service account.")
        except ImportError:
            logger.warning(
                "gspread is not installed – falling back to local CSV logging."
            )
        except Exception as exc:
            logger.error(
                "Google Sheets authentication failed (%s). "
                "Falling back to local CSV logging.",
                exc,
            )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def log_upload(self, data: dict) -> None:
        """Log an upload record.

        Args:
            data: Dictionary containing the following keys:
                - ``date`` (str): Upload date (ISO format preferred).
                - ``topic`` (str): Content topic.
                - ``title`` (str): Video title.
                - ``youtube_url`` (str): Full YouTube URL.
                - ``status`` (str): Upload status (e.g. ``"uploaded"``).
                - ``views_at_1hr`` (int | str): View count at 1 hour.
                - ``reddit_posts`` (str | list): Reddit post URLs.
                - ``render_time`` (float | str): Render duration in seconds.

        The method writes to Google Sheets when available, otherwise
        appends to the local CSV fallback file.
        """
        row = self._data_to_row(data)

        if self._use_sheets:
            try:
                self._log_to_sheets(row)
                return
            except Exception as exc:
                logger.error(
                    "Failed to write to Google Sheets (%s). "
                    "Falling back to CSV for this entry.",
                    exc,
                )

        self._log_to_csv(row)

    # ------------------------------------------------------------------
    # Google Sheets backend
    # ------------------------------------------------------------------

    def _log_to_sheets(self, row: list[str]) -> None:
        """Append *row* to the Google Sheet, creating the sheet if needed.

        Args:
            row: List of cell values matching ``_HEADERS``.

        Raises:
            gspread.exceptions.SpreadsheetNotFound: If the sheet cannot be
                opened or created.
        """
        worksheet = self._get_or_create_worksheet()
        worksheet.append_row(row, value_input_option="USER_ENTERED")
        logger.info("Logged upload to Google Sheet '%s'.", self._sheet_name)

    def _get_or_create_worksheet(self):
        """Return the first worksheet of the target spreadsheet.

        If the spreadsheet does not exist it is created and the header
        row is written.

        Returns:
            gspread.Worksheet: The active worksheet.
        """
        import gspread  # noqa: E402

        try:
            spreadsheet = self._gc.open(self._sheet_name)
            worksheet = spreadsheet.sheet1
            logger.debug("Opened existing sheet '%s'.", self._sheet_name)
        except gspread.exceptions.SpreadsheetNotFound:
            spreadsheet = self._gc.create(self._sheet_name)
            worksheet = spreadsheet.sheet1
            logger.info("Created new spreadsheet '%s'.", self._sheet_name)
            self._setup_sheet(worksheet)

        return worksheet

    @staticmethod
    def _setup_sheet(worksheet) -> None:
        """Write the header row and apply basic formatting.

        Args:
            worksheet: A ``gspread.Worksheet`` instance.
        """
        worksheet.append_row(_HEADERS, value_input_option="USER_ENTERED")
        # Bold the header row via a simple format call
        try:
            worksheet.format("1:1", {"textFormat": {"bold": True}})
        except Exception:
            pass  # formatting is cosmetic; don't fail on it
        logger.info("Initialised sheet with header row.")

    # ------------------------------------------------------------------
    # CSV fallback backend
    # ------------------------------------------------------------------

    def _log_to_csv(self, row: list[str]) -> None:
        """Append *row* to the local CSV fallback file.

        Creates the file and writes the header row if it does not already
        exist.

        Args:
            row: List of cell values matching ``_HEADERS``.
        """
        _CSV_FALLBACK_PATH.parent.mkdir(parents=True, exist_ok=True)
        file_exists = _CSV_FALLBACK_PATH.exists()

        try:
            with open(_CSV_FALLBACK_PATH, "a", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                if not file_exists:
                    writer.writerow(_HEADERS)
                    logger.info("Created CSV fallback file: %s", _CSV_FALLBACK_PATH)
                writer.writerow(row)
            logger.info("Logged upload to CSV: %s", _CSV_FALLBACK_PATH)
        except OSError as exc:
            logger.error("Failed to write to CSV fallback: %s", exc)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _data_to_row(data: dict) -> list[str]:
        """Convert a data dictionary to an ordered list of cell values.

        Args:
            data: Upload metadata dictionary.

        Returns:
            list[str]: Values in the same order as ``_HEADERS``.
        """
        reddit_posts = data.get("reddit_posts", "")
        if isinstance(reddit_posts, list):
            reddit_posts = ", ".join(reddit_posts)

        return [
            str(data.get("date", datetime.now().strftime("%Y-%m-%d"))),
            str(data.get("topic", "")),
            str(data.get("title", "")),
            str(data.get("youtube_url", "")),
            str(data.get("status", "")),
            str(data.get("views_at_1hr", "")),
            str(reddit_posts),
            str(data.get("render_time", "")),
        ]
