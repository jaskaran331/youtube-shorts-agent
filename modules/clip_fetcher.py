import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from config import Config

logger = logging.getLogger(__name__)

class MusicFetcher:
    """Fetches trending background music using yt-dlp."""

    def __init__(self):
        self.temp_dir = str(getattr(Config, "TEMP_DIR", os.path.join(".", "temp")))
        os.makedirs(self.temp_dir, exist_ok=True)
        logger.info("MusicFetcher initialised.")

    def fetch_music(self, topic: str = "funny fast paced brain rot music") -> str | None:
        """Search and download a background music track via yt-dlp."""
        query = "funny cartoon background music royalty free"
        logger.info(f"Fetching background music for query: {query}")
        output_template = os.path.join(self.temp_dir, "music_%(id)s.%(ext)s")
        
        cmd = [
            "yt-dlp",
            f"ytsearch1:{query}",
            "--extract-audio",
            "--audio-format", "mp3",
            "-o", output_template,
            "--no-playlist",
            "--max-downloads", "1",
            "--quiet",
            "--no-warnings"
        ]
        
        try:
            logger.info(f"Running yt-dlp: {' '.join(cmd)}")
            res = subprocess.run(cmd, capture_output=True)
            
            # 101 is "Max downloads reached" which is expected with --max-downloads 1
            if res.returncode not in (0, 101):
                logger.error(f"yt-dlp failed with code {res.returncode}: {res.stderr.decode(errors='ignore')}")
                return None
            
            # Find the downloaded mp3 by checking recently created files
            # yt-dlp might output multiple so we just take the first mp3 in temp
            downloaded = list(Path(self.temp_dir).glob("music_*.mp3"))
            if downloaded:
                # Sort by modified time to get the newest
                downloaded.sort(key=os.path.getmtime, reverse=True)
                logger.info(f"Successfully fetched music: {downloaded[0]}")
                return str(downloaded[0])
            else:
                logger.warning("yt-dlp completed but no mp3 was found.")
                return None
                
        except Exception as e:
            logger.error(f"Failed to fetch music: {e}")
            return None
