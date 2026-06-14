"""
YouTube Shorts Football Agent - Configuration
Loads environment variables and provides typed config access.
"""

import os
import shutil
import glob
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root
PROJECT_ROOT = Path(__file__).parent.resolve()
load_dotenv(PROJECT_ROOT / ".env")


def _find_ffmpeg_dir() -> str:
    """Find the FFmpeg bin directory — checks PATH first, then common install locations."""
    # 1. Check if already on PATH
    ffmpeg_on_path = shutil.which("ffmpeg")
    if ffmpeg_on_path:
        return str(Path(ffmpeg_on_path).parent)

    # 2. Check winget install location
    winget_pattern = os.path.expanduser(
        r"~\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg*\ffmpeg-*\bin"
    )
    matches = glob.glob(winget_pattern)
    if matches:
        return matches[0]

    # 3. Check common Windows locations
    for candidate in [
        r"C:\ffmpeg\bin",
        r"C:\Program Files\ffmpeg\bin",
        r"C:\tools\ffmpeg\bin",
    ]:
        if os.path.isfile(os.path.join(candidate, "ffmpeg.exe")):
            return candidate

    return ""  # Not found


_FFMPEG_DIR = _find_ffmpeg_dir()


class Config:
    """Central configuration for the YouTube Shorts Agent."""

    # FFmpeg binaries
    FFMPEG_DIR = _FFMPEG_DIR
    FFMPEG_BIN = os.path.join(_FFMPEG_DIR, "ffmpeg") if _FFMPEG_DIR else "ffmpeg"
    FFPROBE_BIN = os.path.join(_FFMPEG_DIR, "ffprobe") if _FFMPEG_DIR else "ffprobe"

    # Project paths
    PROJECT_ROOT = PROJECT_ROOT
    ASSETS_DIR = PROJECT_ROOT / "assets"
    FONTS_DIR = ASSETS_DIR / "fonts"
    MUSIC_DIR = ASSETS_DIR / "music"
    OUTPUT_DIR = PROJECT_ROOT / "output"
    TEMP_DIR = PROJECT_ROOT / "temp"
    CREDENTIALS_DIR = PROJECT_ROOT / "credentials"

    # Pexels API
    PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")

    # YouTube
    YOUTUBE_CLIENT_SECRETS_PATH = PROJECT_ROOT / os.getenv(
        "YOUTUBE_CLIENT_SECRETS_PATH", "credentials/client_secrets.json"
    )
    YOUTUBE_CHANNEL_NAME = os.getenv("YOUTUBE_CHANNEL_NAME", "KickoffShorts")

    # TTS Engine
    TTS_ENGINE = os.getenv("TTS_ENGINE", "elevenlabs")  # "elevenlabs" or "edge"
    TTS_VOICE = os.getenv("TTS_VOICE", "en-GB-RyanNeural")
    ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "KPrt1G5N16P6KAU8C1k8iLRWQc1F5RMHnlkUOsQyblNixs3G860sM00o")
    ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "ErXwobaYiN019PkySvjV")

    # Gemini LLM (for intelligent script generation)
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "AQ.Ab8RN6LWkBqa3y5Qb32ytr6PbGf4aBBLY-tS55SDgcMf8LccxA")

    # Reddit
    REDDIT_CLIENT_ID = os.getenv("REDDIT_CLIENT_ID", "")
    REDDIT_CLIENT_SECRET = os.getenv("REDDIT_CLIENT_SECRET", "")
    REDDIT_USERNAME = os.getenv("REDDIT_USERNAME", "")
    REDDIT_PASSWORD = os.getenv("REDDIT_PASSWORD", "")

    # Google Sheets
    GOOGLE_SHEETS_CREDS_PATH = PROJECT_ROOT / os.getenv(
        "GOOGLE_SHEETS_CREDS_PATH", "credentials/sheets_credentials.json"
    )
    SHEET_NAME = os.getenv("SHEET_NAME", "YouTube Shorts Log")

    # Upload schedule
    UPLOAD_TIME = os.getenv("UPLOAD_TIME", "17:00")
    TIMEZONE = os.getenv("TIMEZONE", "Europe/London")

    # Video specs
    VIDEO_WIDTH = 1080
    VIDEO_HEIGHT = 1920
    VIDEO_FPS = 30
    VIDEO_CRF = 23
    MIN_DURATION = 30
    MAX_DURATION = 55

    # Font
    FONT_FILE = FONTS_DIR / "Montserrat-Bold.ttf"
    FONT_SIZE = 58
    FONT_COLOR = "white"
    FONT_BORDER_WIDTH = 3
    FONT_BORDER_COLOR = "black"

    # Background music volume (0.0 - 1.0)
    MUSIC_VOLUME = 0.15

    @classmethod
    def validate(cls):
        """Validate that required config values are present."""
        errors = []
        if not cls.PEXELS_API_KEY:
            errors.append("PEXELS_API_KEY is required")

        # Inject FFmpeg directory into PATH if found
        if cls.FFMPEG_DIR and cls.FFMPEG_DIR not in os.environ.get("PATH", ""):
            os.environ["PATH"] = cls.FFMPEG_DIR + os.pathsep + os.environ.get("PATH", "")
            print(f"  FFmpeg dir added to PATH: {cls.FFMPEG_DIR}")

        # Check FFmpeg is accessible
        ffmpeg_exe = cls.FFMPEG_BIN + (".exe" if os.name == "nt" else "")
        if os.path.isfile(ffmpeg_exe) or shutil.which("ffmpeg"):
            print(f"  FFmpeg:      ✅ Found ({cls.FFMPEG_BIN})")
        else:
            errors.append("FFmpeg not found. Install via: winget install Gyan.FFmpeg")

        # Ensure directories exist
        for d in [cls.OUTPUT_DIR, cls.TEMP_DIR, cls.CREDENTIALS_DIR]:
            d.mkdir(parents=True, exist_ok=True)

        if errors:
            print("⚠️  Configuration errors:")
            for e in errors:
                print(f"   - {e}")
            return False

        print("✅ Configuration validated successfully")
        return True

    @classmethod
    def info(cls):
        """Print current configuration summary."""
        print("=" * 50)
        print("⚽ YouTube Shorts Football Agent — Config")
        print("=" * 50)
        print(f"  TTS Engine:    {cls.TTS_ENGINE} ({cls.TTS_VOICE})")
        print(f"  Pexels Key:    {'✅ Set' if cls.PEXELS_API_KEY else '❌ Missing'}")
        print(f"  YouTube Auth:  {'✅ Found' if cls.YOUTUBE_CLIENT_SECRETS_PATH.exists() else '⚠️  Not found'}")
        print(f"  Reddit:        {'✅ Set' if cls.REDDIT_CLIENT_ID else '⚠️  Not configured'}")
        print(f"  Google Sheets: {'✅ Found' if cls.GOOGLE_SHEETS_CREDS_PATH.exists() else '⚠️  Not found'}")
        print(f"  Upload Time:   {cls.UPLOAD_TIME} ({cls.TIMEZONE})")
        print(f"  Output Dir:    {cls.OUTPUT_DIR}")
        print("=" * 50)


if __name__ == "__main__":
    Config.validate()
    Config.info()
