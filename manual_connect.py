"""
YouTube Manual Connector
=========================
Authenticates your YouTube account using a manual copy-paste flow.
No browser auto-open required.

Run:  python manual_connect.py
"""

import sys
import os
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.resolve()
sys.path.insert(0, str(PROJECT_ROOT))

CREDENTIALS_DIR = PROJECT_ROOT / "credentials"
CLIENT_SECRETS_PATH = CREDENTIALS_DIR / "client_secrets.json"
YOUTUBE_TOKEN_PATH = CREDENTIALS_DIR / "youtube_token.json"


def main():
    print("\n" + "=" * 60)
    print("  ⚽ YouTube Manual Connector")
    print("=" * 60)

    # Check client secrets
    if not CLIENT_SECRETS_PATH.exists():
        print("  ❌ client_secrets.json not found!")
        sys.exit(1)

    with open(CLIENT_SECRETS_PATH, "r") as f:
        secrets = json.load(f)

    client_info = secrets.get("installed", {})
    client_id = client_info.get("client_id", "")
    client_secret = client_info.get("client_secret", "")
    token_uri = client_info.get("token_uri", "https://oauth2.googleapis.com/token")

    if not client_id or not client_secret:
        print("  ❌ Invalid client_secrets.json")
        sys.exit(1)

    print(f"  ✅ Client secrets loaded (Project: {client_info.get('project_id', 'unknown')})")

    # Build the auth URL with OOB redirect (manual code entry)
    scopes = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.force-ssl"
    redirect_uri = "urn:ietf:wg:oauth:2.0:oob"

    auth_url = (
        f"https://accounts.google.com/o/oauth2/auth"
        f"?response_type=code"
        f"&client_id={client_id}"
        f"&redirect_uri={redirect_uri}"
        f"&scope={scopes.replace(' ', '+')}"
        f"&access_type=offline"
        f"&prompt=consent"
    )

    print()
    print("  " + "─" * 56)
    print("  Open this URL in your browser:")
    print("  " + "─" * 56)
    print()
    print(f"  {auth_url}")
    print()
    print("  " + "─" * 56)
    print("  Steps:")
    print("    1. Copy the URL above and paste it in your browser")
    print("    2. Sign in with your YouTube account")
    print("    3. Click 'Continue' past unverified app warning")
    print("    4. Allow all permissions")
    print("    5. Copy the authorization code shown on screen")
    print("    6. Paste it below")
    print("  " + "─" * 56)
    print()

    # Try to open browser automatically too
    try:
        import webbrowser
        webbrowser.open(auth_url)
        print("  (Browser should have opened automatically)")
        print()
    except Exception:
        pass

    auth_code = input("  Paste authorization code here: ").strip()

    if not auth_code:
        print("  ❌ No code entered.")
        sys.exit(1)

    # Exchange code for tokens
    print("\n  ℹ️  Exchanging code for tokens...")

    import urllib.request
    import urllib.parse

    token_data = urllib.parse.urlencode({
        "code": auth_code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }).encode("utf-8")

    req = urllib.request.Request(token_uri, data=token_data, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")

    try:
        with urllib.request.urlopen(req) as resp:
            token_response = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8")
        print(f"  ❌ Token exchange failed: {error_body}")
        sys.exit(1)

    # Save token in google-auth format
    token_json = {
        "token": token_response.get("access_token"),
        "refresh_token": token_response.get("refresh_token"),
        "token_uri": token_uri,
        "client_id": client_id,
        "client_secret": client_secret,
        "scopes": scopes.split(" "),
    }

    CREDENTIALS_DIR.mkdir(parents=True, exist_ok=True)
    with open(YOUTUBE_TOKEN_PATH, "w", encoding="utf-8") as f:
        json.dump(token_json, f, indent=2)

    print(f"  ✅ Token saved to: {YOUTUBE_TOKEN_PATH}")

    # Test the connection
    print("\n  ℹ️  Testing YouTube connection...")
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials.from_authorized_user_file(str(YOUTUBE_TOKEN_PATH))
        service = build("youtube", "v3", credentials=creds)
        response = service.channels().list(part="snippet,statistics", mine=True).execute()

        if response.get("items"):
            ch = response["items"][0]
            print()
            print(f"  🎬 Channel:  {ch['snippet']['title']}")
            print(f"  🆔 ID:       {ch['id']}")
            print(f"  👥 Subs:     {ch['statistics'].get('subscriberCount', 'N/A')}")
            print(f"  📹 Videos:   {ch['statistics'].get('videoCount', 'N/A')}")
            print()
            print("  ✅ YouTube connection works perfectly!")
        else:
            print("  ⚠️  No channel found. Make sure you logged in with the right account.")
    except Exception as e:
        print(f"  ⚠️  Connection test failed: {e}")
        print("  The token was saved — it may still work for uploads.")

    print("\n" + "=" * 60)
    print("  🎉 SETUP COMPLETE!")
    print("=" * 60)
    print()
    print("  Run the pipeline:")
    print("    python main.py --topic \"Your Topic Here\"")
    print()


if __name__ == "__main__":
    main()
