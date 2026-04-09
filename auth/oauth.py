"""
auth/oauth.py — eBay OAuth 2.0 authorization code grant.

Flow:
  1. Build authorization URL
  2. Open browser → user consents
  3. Local callback server captures the code
  4. Exchange code for access + refresh tokens
  5. Persist tokens via token_store

Access tokens expire in 2 hours. Refresh tokens last 18 months.
"""

from __future__ import annotations

import base64
import threading
import webbrowser
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import requests

from auth import token_store
from config.settings import OAUTH_SCOPES, get_config

CALLBACK_PORT = 8080
CALLBACK_PATH = "/callback"


# ── Authorization URL ─────────────────────────────────────────────────────────

def build_auth_url() -> str:
    cfg = get_config()
    params = {
        "client_id": cfg.active_app_id,
        "redirect_uri": cfg.ebay_redirect_uri,
        "response_type": "code",
        "scope": " ".join(OAUTH_SCOPES),
    }
    return f"{cfg.auth_url}?{urlencode(params)}"


# ── Local callback server ─────────────────────────────────────────────────────

_auth_code: str | None = None
_server_done = threading.Event()


class _CallbackHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        global _auth_code
        parsed = urlparse(self.path)
        if parsed.path == CALLBACK_PATH:
            qs = parse_qs(parsed.query)
            _auth_code = qs.get("code", [None])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            body = b"<h2>Authorization complete. Return to the terminal.</h2>"
            self.wfile.write(body)
            _server_done.set()

    def log_message(self, *args):
        pass  # suppress request logs


def _wait_for_code(timeout: int = 120) -> str:
    server = HTTPServer(("localhost", CALLBACK_PORT), _CallbackHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    _server_done.wait(timeout=timeout)
    server.shutdown()
    if not _auth_code:
        raise RuntimeError("Authorization timed out or was cancelled.")
    return _auth_code


# ── Token exchange ────────────────────────────────────────────────────────────

def _basic_auth_header() -> str:
    cfg = get_config()
    creds = f"{cfg.active_app_id}:{cfg.active_cert_id}"
    return "Basic " + base64.b64encode(creds.encode()).decode()


def _exchange_code(code: str) -> dict:
    cfg = get_config()
    resp = requests.post(
        cfg.token_url,
        headers={
            "Authorization": _basic_auth_header(),
            "Content-Type": "application/x-www-form-urlencoded",
        },
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": cfg.ebay_redirect_uri,
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def _save_tokens(raw: dict) -> None:
    expires_in = int(raw.get("expires_in", 7200))
    expires_at = (datetime.now(timezone.utc) + timedelta(seconds=expires_in)).isoformat()
    token_store.save({
        "access_token":  raw["access_token"],
        "refresh_token": raw.get("refresh_token"),
        "expires_at":    expires_at,
        "token_type":    raw.get("token_type", "User Access Token"),
    })


# ── Refresh ───────────────────────────────────────────────────────────────────

def refresh_access_token() -> None:
    refresh_token = token_store.get_refresh_token()
    if not refresh_token:
        raise RuntimeError("No refresh token stored. Run the auth flow again.")
    cfg = get_config()
    resp = requests.post(
        cfg.token_url,
        headers={
            "Authorization": _basic_auth_header(),
            "Content-Type": "application/x-www-form-urlencoded",
        },
        data={
            "grant_type":    "refresh_token",
            "refresh_token": refresh_token,
            "scope":         " ".join(OAUTH_SCOPES),
        },
        timeout=30,
    )
    resp.raise_for_status()
    _save_tokens(resp.json())


# ── Public API ────────────────────────────────────────────────────────────────

def run_auth_flow() -> None:
    """Full browser-based authorization flow. Saves tokens on success."""
    cfg = get_config()
    if not cfg.has_ebay_credentials():
        raise RuntimeError(
            "eBay credentials not configured. Fill in EBAY_APP_ID / EBAY_CERT_ID "
            "(or sandbox equivalents) in .env."
        )
    global _auth_code, _server_done
    _auth_code = None
    _server_done.clear()

    url = build_auth_url()
    print(f"\nOpening browser for eBay authorization ({cfg.ebay_environment})...")
    print(f"If the browser doesn't open, visit:\n  {url}\n")
    webbrowser.open(url)

    code = _wait_for_code()
    raw = _exchange_code(code)
    _save_tokens(raw)
    print("Authorization complete. Tokens saved.")


def get_valid_access_token() -> str:
    """Return a valid access token, refreshing if needed."""
    if token_store.is_access_token_expired():
        refresh_access_token()
    token = token_store.get_access_token()
    if not token:
        raise RuntimeError("No access token. Run `python run_pipeline.py auth` first.")
    return token
