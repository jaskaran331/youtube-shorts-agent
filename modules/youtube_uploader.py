"""
YouTube Uploader Module
=======================

Handles video uploads to YouTube via the Data API v3, including:
- OAuth 2.0 authentication with token persistence
- Resumable video uploads with progress tracking
- Playlist management (find or create, then add)
- Video statistics retrieval
- Quota-aware error handling (1,600 units/upload, 10,000 daily)

Usage:
    uploader = YouTubeUploader()
    service = uploader.authenticate()
    result = uploader.upload("video.mp4", {"title": "...", "description": "..."})
    uploader.add_to_playlist(result["video_id"])
"""

import sys
import os
import json
import logging
import time
from pathlib import Path
from typing import Optional

# Ensure parent directory is on path for config imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import Config

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError

logger = logging.getLogger(__name__)

# YouTube API quota costs (for reference / internal tracking)
_QUOTA_COST_UPLOAD = 1600
_QUOTA_COST_LIST = 1
_QUOTA_COST_INSERT = 50
_DAILY_QUOTA_LIMIT = 10000

# OAuth 2.0 scopes required for uploading and managing content
_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]

# Retriable HTTP status codes for resumable uploads
_RETRIABLE_STATUS_CODES = [500, 502, 503, 504]

# Maximum number of retries for a single upload chunk
_MAX_RETRIES = 5


class YouTubeUploader:
    """Manages YouTube video uploads, playlists, and analytics via Data API v3.

    Attributes:
        service: Authenticated YouTube API service object (populated after
                 calling :meth:`authenticate`).
        _token_path: Filesystem path where the OAuth token is cached.
        _daily_quota_used: Rough internal counter for quota consumption.
    """

    def __init__(self) -> None:
        self.service = None
        self._token_path = Path("credentials/youtube_token.json")
        self._daily_quota_used: int = 0
        logger.info("YouTubeUploader initialised.")

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    def authenticate(self) -> object:
        """Authenticate with YouTube using OAuth 2.0 and return the service.

        The method follows this flow:
        1. Try to load an existing token from ``credentials/youtube_token.json``.
        2. If the token is expired but has a refresh token, refresh it.
        3. If no valid token exists, run the ``InstalledAppFlow`` using the
           client secrets file specified in ``Config.YOUTUBE_CLIENT_SECRETS_PATH``.
        4. Persist the new token for future runs.

        Returns:
            googleapiclient.discovery.Resource: An authenticated YouTube
            Data API v3 service object.

        Raises:
            FileNotFoundError: If the client secrets file does not exist.
            google.auth.exceptions.RefreshError: If token refresh fails.
        """
        creds: Optional[Credentials] = None

        # 1. Attempt to load cached credentials
        if self._token_path.exists():
            try:
                creds = Credentials.from_authorized_user_file(
                    str(self._token_path), _SCOPES
                )
                logger.info("Loaded cached YouTube credentials.")
            except Exception as exc:
                logger.warning("Failed to load cached token: %s", exc)
                creds = None

        # 2. Refresh or re-authorise
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                logger.info("Refreshed YouTube credentials.")
            except Exception as exc:
                logger.warning("Token refresh failed (%s); re-authorising.", exc)
                creds = None

        if not creds or not creds.valid:
            secrets_path = Path(Config.YOUTUBE_CLIENT_SECRETS_PATH)
            if not secrets_path.exists():
                raise FileNotFoundError(
                    f"Client secrets file not found: {secrets_path}"
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(secrets_path), _SCOPES
            )
            creds = flow.run_local_server(port=0)
            logger.info("Completed OAuth flow for YouTube.")

        # 3. Persist token
        self._token_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._token_path, "w", encoding="utf-8") as token_file:
            token_file.write(creds.to_json())
        logger.info("Saved YouTube credentials to %s.", self._token_path)

        # 4. Build service
        self.service = build("youtube", "v3", credentials=creds)
        return self.service

    # ------------------------------------------------------------------
    # Upload
    # ------------------------------------------------------------------

    def upload(self, video_path: str, metadata: dict) -> dict:
        """Upload a video to YouTube using a resumable upload.

        Args:
            video_path: Absolute or relative path to the video file.
            metadata: Dictionary with the following keys:
                - ``title`` (str): Video title (max 100 chars).
                - ``description`` (str): Video description.
                - ``tags`` (list[str]): List of tags.
                - ``categoryId`` (str | int, optional): YouTube category
                  (defaults to ``17`` – Sports).
                - ``privacyStatus`` (str, optional): One of ``public``,
                  ``private``, ``unlisted`` (defaults to ``public``).

        Returns:
            dict: ``{"video_id": str, "url": str, "status": str}``

        Raises:
            FileNotFoundError: If *video_path* does not exist.
            RuntimeError: If the daily quota would be exceeded.
            HttpError: On non-retriable API errors.
        """
        self._ensure_authenticated()

        video_file = Path(video_path)
        if not video_file.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")

        # Quota guard
        if self._daily_quota_used + _QUOTA_COST_UPLOAD > _DAILY_QUOTA_LIMIT:
            raise RuntimeError(
                f"Daily quota limit approaching. Used ~{self._daily_quota_used} "
                f"of {_DAILY_QUOTA_LIMIT} units; upload costs {_QUOTA_COST_UPLOAD}."
            )

        body = {
            "snippet": {
                "title": metadata.get("title", "Football Short")[:100],
                "description": metadata.get("description", ""),
                "tags": metadata.get("tags", []),
                "categoryId": str(metadata.get("categoryId", 17)),
            },
            "status": {
                "privacyStatus": metadata.get("privacyStatus", "public"),
                "selfDeclaredMadeForKids": False,
            },
        }

        media = MediaFileUpload(
            str(video_file),
            chunksize=10 * 1024 * 1024,  # 10 MiB chunks
            resumable=True,
            mimetype="video/*",
        )

        request = self.service.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media,
        )

        response = self._execute_resumable_upload(request)
        video_id = response["id"]
        self._daily_quota_used += _QUOTA_COST_UPLOAD

        result = {
            "video_id": video_id,
            "url": f"https://www.youtube.com/shorts/{video_id}",
            "status": response.get("status", {}).get("uploadStatus", "unknown"),
        }
        logger.info(
            "Upload complete: %s (quota used: ~%d/%d)",
            result["url"],
            self._daily_quota_used,
            _DAILY_QUOTA_LIMIT,
        )
        return result

    def _execute_resumable_upload(self, request) -> dict:
        """Drive a resumable upload to completion with retry logic.

        Args:
            request: The ``MediaUpload`` request object.

        Returns:
            dict: The API response for the completed upload.

        Raises:
            HttpError: On a non-retriable error after exhausting retries.
        """
        response = None
        retries = 0

        while response is None:
            try:
                status, response = request.next_chunk()
                if status:
                    progress_pct = int(status.progress() * 100)
                    logger.info("Upload progress: %d%%", progress_pct)
            except HttpError as exc:
                if exc.resp.status in _RETRIABLE_STATUS_CODES and retries < _MAX_RETRIES:
                    retries += 1
                    wait = 2 ** retries
                    logger.warning(
                        "Retriable error %s; retrying in %ds (attempt %d/%d).",
                        exc.resp.status,
                        wait,
                        retries,
                        _MAX_RETRIES,
                    )
                    time.sleep(wait)
                else:
                    logger.error("Upload failed: %s", exc)
                    raise

        return response

    # ------------------------------------------------------------------
    # Playlist management
    # ------------------------------------------------------------------

    def add_to_playlist(
        self,
        video_id: str,
        playlist_name: str = "Daily Brain Rot Shorts",
    ) -> str:
        """Add a video to a playlist, creating the playlist if necessary.

        Args:
            video_id: YouTube video ID to add.
            playlist_name: Human-readable playlist name.

        Returns:
            str: The playlist ID the video was added to.

        Raises:
            HttpError: On API errors.
        """
        self._ensure_authenticated()

        playlist_id = self._find_playlist(playlist_name)

        if playlist_id is None:
            playlist_id = self._create_playlist(playlist_name)
            logger.info("Created playlist '%s' (%s).", playlist_name, playlist_id)

        self.service.playlistItems().insert(
            part="snippet",
            body={
                "snippet": {
                    "playlistId": playlist_id,
                    "resourceId": {
                        "kind": "youtube#video",
                        "videoId": video_id,
                    },
                }
            },
        ).execute()
        self._daily_quota_used += _QUOTA_COST_INSERT

        logger.info("Added video %s to playlist %s.", video_id, playlist_id)
        return playlist_id

    def _find_playlist(self, name: str) -> Optional[str]:
        """Search the authenticated channel's playlists for *name*.

        Returns:
            The playlist ID if found, otherwise ``None``.
        """
        next_page: Optional[str] = None
        while True:
            response = (
                self.service.playlists()
                .list(part="snippet", mine=True, maxResults=50, pageToken=next_page)
                .execute()
            )
            self._daily_quota_used += _QUOTA_COST_LIST
            for item in response.get("items", []):
                if item["snippet"]["title"] == name:
                    return item["id"]
            next_page = response.get("nextPageToken")
            if not next_page:
                break
        return None

    def _create_playlist(self, name: str) -> str:
        """Create a new public playlist with the given *name*.

        Returns:
            The newly created playlist's ID.
        """
        response = (
            self.service.playlists()
            .insert(
                part="snippet,status",
                body={
                    "snippet": {
                        "title": name,
                        "description": f"Auto-managed playlist: {name}",
                    },
                    "status": {"privacyStatus": "public"},
                },
            )
            .execute()
        )
        self._daily_quota_used += _QUOTA_COST_INSERT
        return response["id"]

    # ------------------------------------------------------------------
    # Analytics
    # ------------------------------------------------------------------

    def get_video_stats(self, video_id: str) -> dict:
        """Retrieve basic statistics for a video.

        Args:
            video_id: YouTube video ID.

        Returns:
            dict: Keys include ``viewCount``, ``likeCount``, ``commentCount``,
            ``favoriteCount``, or an empty dict on failure.
        """
        self._ensure_authenticated()

        try:
            response = (
                self.service.videos()
                .list(part="statistics", id=video_id)
                .execute()
            )
            self._daily_quota_used += _QUOTA_COST_LIST
            items = response.get("items", [])
            if items:
                stats = items[0].get("statistics", {})
                logger.info("Stats for %s: %s", video_id, stats)
                return stats
            logger.warning("No items returned for video %s.", video_id)
            return {}
        except HttpError as exc:
            logger.error("Failed to fetch stats for %s: %s", video_id, exc)
            return {}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _ensure_authenticated(self) -> None:
        """Raise if the service has not been authenticated yet."""
        if self.service is None:
            raise RuntimeError(
                "YouTube service not authenticated. Call authenticate() first."
            )
