"""
YouTube & Google Account Connector (v2)
========================================
Connects your YouTube channel to the Shorts pipeline.
Run:  python setup_connector.py
"""

import sys
import os
import json
import webbrowser
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.resolve()
sys.path.insert(0, str(PROJECT_ROOT))

CREDENTIALS_DIR = PROJECT_ROOT / "credentials"
CLIENT_SECRETS_PATH = CREDENTIALS_DIR / "client_secrets.json"
YOUTUBE_TOKEN_PATH = CREDENTIALS_DIR / "youtube_token.json"


def ok(msg):    print(f"  ✅ {msg}")
def warn(msg):  print(f"  ⚠️  {msg}")
def err(msg):   print(f"  ❌ {msg}")
def info(msg):  print(f"  ℹ️  {msg}")
def step(n, msg): print(f"\n{'='*60}\n  STEP {n}: {msg}\n{'='*60}")


def check_dependencies():
    missing = []
    for pkg, name in [("google.oauth2.credentials", "google-auth"),
                      ("google_auth_oauthlib.flow", "google-auth-oauthlib"),
                      ("googleapiclient.discovery", "google-api-python-client")]:
        try:
            __import__(pkg)
        except ImportError:
            missing.append(name)
    if missing:
        err(f"Missing: {', '.join(missing)}")
        print(f"  Install: pip install {' '.join(missing)}")
        return False
    ok("All required packages installed.")
    return True


def validate_client_secrets():
    if not CLIENT_SECRETS_PATH.exists():
        err(f"client_secrets.json not found at: {CLIENT_SECRETS_PATH}")
        return False
    try:
        with open(CLIENT_SECRETS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if "installed" not in data:
            err("Credentials must be 'Desktop app' type (not 'web').")
            return False
        client_id = data["installed"].get("client_id", "")
        if not client_id:
            err("client_id missing.")
            return False
        ok("client_secrets.json is valid.")
        info(f"Project: {data['installed'].get('project_id', 'unknown')}")
        return True
    except json.JSONDecodeError:
        err("client_secrets.json is not valid JSON.")
        return False


def authenticate_youtube():
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request

    SCOPES = [
        "https://www.googleapis.com/auth/youtube.upload",
        "https://www.googleapis.com/auth/youtube.force-ssl",
    ]

    creds = None

    # Try existing token
    if YOUTUBE_TOKEN_PATH.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(YOUTUBE_TOKEN_PATH), SCOPES)
            if creds and creds.valid:
                ok("Existing token is still valid!")
                return creds
            elif creds and creds.expired and creds.refresh_token:
                info("Token expired, refreshing...")
                creds.refresh(Request())
                ok("Token refreshed!")
                with open(YOUTUBE_TOKEN_PATH, "w", encoding="utf-8") as f:
                    f.write(creds.to_json())
                return creds
        except Exception as e:
            warn(f"Existing token unusable: {e}")
            creds = None

    # Delete any stale token to prevent state issues
    if YOUTUBE_TOKEN_PATH.exists():
        YOUTUBE_TOKEN_PATH.unlink()

    print()
    print("  ┌──────────────────────────────────────────────────────┐")
    print("  │  A browser window will open for Google sign-in.     │")
    print("  │                                                      │")
    print("  │  1. Choose your YouTube channel's Google account     │")
    print("  │  2. Click 'Continue' (ignore 'unverified' warning)  │")
    print("  │  3. Check ALL permission boxes and click 'Continue' │")
    print("  │  4. Browser shows 'success' — you can close the tab │")
    print("  │                                                      │")
    print("  │  ⚠️  IMPORTANT: Only use the URL that appears       │")
    print("  │     below — do NOT use any old/cached URLs!         │")
    print("  └──────────────────────────────────────────────────────┘")
    print()

    try:
        flow = InstalledAppFlow.from_client_secrets_file(
            str(CLIENT_SECRETS_PATH), SCOPES
        )

        # Use port=0 to auto-select a free port, avoiding conflicts
        creds = flow.run_local_server(
            port=0,
            open_browser=True,
            success_message=(
                "✅ Authentication successful! You can close this tab "
                "and return to the terminal."
            ),
        )

    except Exception as e:
        err(f"OAuth flow failed: {e}")
        print(f"\n  Error: {e}")
        print("\n  Fixes:")
        print("  - Close ALL Google sign-in tabs in your browser first")
        print("  - Clear browser cookies for accounts.google.com")
        print("  - Make sure YouTube Data API v3 is enabled")
        print("  - Re-run this script: python setup_connector.py")
        return None

    # Save token
    CREDENTIALS_DIR.mkdir(parents=True, exist_ok=True)
    with open(YOUTUBE_TOKEN_PATH, "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    ok(f"Token saved to: {YOUTUBE_TOKEN_PATH}")
    return creds


def test_youtube_connection(creds):
    from googleapiclient.discovery import build

    info("Testing YouTube API connection...")
    try:
        service = build("youtube", "v3", credentials=creds)
        response = service.channels().list(part="snippet,statistics", mine=True).execute()

        if not response.get("items"):
            warn("No YouTube channel found for this account.")
            return False

        ch = response["items"][0]
        name = ch["snippet"]["title"]
        cid = ch["id"]
        subs = ch["statistics"].get("subscriberCount", "N/A")
        vids = ch["statistics"].get("videoCount", "N/A")

        print()
        print(f"  🎬 Channel:  {name}")
        print(f"  🆔 ID:       {cid}")
        print(f"  👥 Subs:     {subs}")
        print(f"  📹 Videos:   {vids}")
        print()
        ok("YouTube connection works perfectly!")
        return True

    except Exception as e:
        err(f"API test failed: {e}")
        print("  Enable YouTube Data API v3 at:")
        print("  https://console.cloud.google.com/apis/library/youtube.googleapis.com")
        return False


def main():
    print("\n" + "=" * 60)
    print("  ⚽ YouTube Shorts Agent — Account Connector")
    print("=" * 60)

    step(1, "Checking Dependencies")
    if not check_dependencies():
        sys.exit(1)

    step(2, "Validating Client Secrets")
    if not validate_client_secrets():
        sys.exit(1)

    step(3, "YouTube Authentication")
    creds = authenticate_youtube()
    if not creds:
        sys.exit(1)
    ok("Authentication complete!")

    step(4, "Testing YouTube Connection")
    test_youtube_connection(creds)

    print("\n" + "=" * 60)
    print("  🎉 SETUP COMPLETE!")
    print("=" * 60)
    print()
    print("  Your YouTube channel is connected. Run the pipeline:")
    print("    python main.py --topic \"Your Topic Here\"")
    print()


if __name__ == "__main__":
    main()
