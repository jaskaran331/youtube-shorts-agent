"""
YouTube Connector v4 — Two-step approach.
Step 1: Run this script. It starts a server AND writes the auth URL to auth_url.txt
Step 2: Open auth_url.txt content in browser manually.
"""
import sys, os, json, hashlib, base64, secrets, time, threading, urllib.parse, urllib.request
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.resolve()
CREDENTIALS_DIR = PROJECT_ROOT / "credentials"
CLIENT_SECRETS_PATH = CREDENTIALS_DIR / "client_secrets.json"
YOUTUBE_TOKEN_PATH = CREDENTIALS_DIR / "youtube_token.json"
AUTH_URL_FILE = PROJECT_ROOT / "auth_url.txt"
PORT = 8095
REDIRECT_URI = f"http://localhost:{PORT}"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]

_auth_code = None
_auth_error = None
_code_verifier = None

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        global _auth_code, _auth_error
        from urllib.parse import urlparse, parse_qs
        q = parse_qs(urlparse(self.path).query)
        if "code" in q:
            _auth_code = q["code"][0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<html><body style='font-family:Arial;text-align:center;padding:60px;background:#0f172a;color:white'><h1 style='color:#22c55e'>Authentication Successful!</h1><p>You can close this tab now.</p></body></html>")
        else:
            _auth_error = q.get("error", ["unknown"])[0]
            self.send_response(400)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(f"<html><body><h1>Error: {_auth_error}</h1></body></html>".encode())
    def log_message(self, *a): pass

def main():
    global _code_verifier
    print("\n  ⚽ YouTube Connector v4")
    print("  " + "="*50)

    with open(CLIENT_SECRETS_PATH) as f:
        ci = json.load(f)["installed"]

    # PKCE
    _code_verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(_code_verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)

    auth_url = "https://accounts.google.com/o/oauth2/auth?" + urllib.parse.urlencode({
        "response_type": "code",
        "client_id": ci["client_id"],
        "redirect_uri": REDIRECT_URI,
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })

    # Write URL to file so it can be opened externally
    with open(AUTH_URL_FILE, "w") as f:
        f.write(auth_url)
    print(f"  ✅ Auth URL saved to: {AUTH_URL_FILE}")
    print(f"  ℹ️  Waiting on port {PORT} for callback...")

    # Start server
    server = HTTPServer(("localhost", PORT), Handler)
    server.timeout = 300

    # Handle one request (the OAuth callback)
    server.handle_request()
    server.server_close()

    if _auth_error:
        print(f"  ❌ Error: {_auth_error}")
        sys.exit(1)
    if not _auth_code:
        print("  ❌ No auth code received (timed out).")
        sys.exit(1)

    print("  ✅ Authorization code received!")

    # Exchange for token
    print("  ℹ️  Exchanging for tokens...")
    token_data = urllib.parse.urlencode({
        "code": _auth_code,
        "client_id": ci["client_id"],
        "client_secret": ci["client_secret"],
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code",
        "code_verifier": _code_verifier,
    }).encode()

    req = urllib.request.Request(ci.get("token_uri", "https://oauth2.googleapis.com/token"), data=token_data)
    req.add_header("Content-Type", "application/x-www-form-urlencoded")

    try:
        with urllib.request.urlopen(req) as resp:
            tokens = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        print(f"  ❌ Token exchange failed: {e.read().decode()}")
        sys.exit(1)

    # Save
    token_json = {
        "token": tokens["access_token"],
        "refresh_token": tokens.get("refresh_token"),
        "token_uri": ci.get("token_uri", "https://oauth2.googleapis.com/token"),
        "client_id": ci["client_id"],
        "client_secret": ci["client_secret"],
        "scopes": SCOPES,
    }
    CREDENTIALS_DIR.mkdir(parents=True, exist_ok=True)
    with open(YOUTUBE_TOKEN_PATH, "w") as f:
        json.dump(token_json, f, indent=2)
    print(f"  ✅ Token saved!")

    # Test
    print("  ℹ️  Testing connection...")
    sys.path.insert(0, str(PROJECT_ROOT))
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials.from_authorized_user_file(str(YOUTUBE_TOKEN_PATH), SCOPES)
    svc = build("youtube", "v3", credentials=creds)
    resp = svc.channels().list(part="snippet,statistics", mine=True).execute()
    if resp.get("items"):
        ch = resp["items"][0]
        print(f"  🎬 Channel: {ch['snippet']['title']}")
        print(f"  👥 Subs: {ch['statistics'].get('subscriberCount','N/A')}")
        print(f"  📹 Videos: {ch['statistics'].get('videoCount','N/A')}")
    print("\n  🎉 DONE! Run: python main.py --topic \"...\"")

    # Cleanup
    AUTH_URL_FILE.unlink(missing_ok=True)

if __name__ == "__main__":
    main()
