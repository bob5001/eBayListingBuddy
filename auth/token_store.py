"""
auth/token_store.py — Token persistence and expiry detection.

Tokens are stored as JSON at the path configured by EBAY_TOKEN_PATH.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from config.settings import get_config


def _path() -> Path:
    return get_config().ebay_token_path


def load() -> Optional[dict]:
    p = _path()
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


def save(tokens: dict) -> None:
    _path().write_text(json.dumps(tokens, indent=2))


def get_access_token() -> Optional[str]:
    tokens = load()
    return tokens.get("access_token") if tokens else None


def get_refresh_token() -> Optional[str]:
    tokens = load()
    return tokens.get("refresh_token") if tokens else None


def is_access_token_expired() -> bool:
    tokens = load()
    if not tokens or "expires_at" not in tokens:
        return True
    expires_at = datetime.fromisoformat(tokens["expires_at"])
    # Treat as expired 60 seconds early to avoid edge cases
    return datetime.now(timezone.utc).timestamp() >= expires_at.timestamp() - 60


def clear() -> None:
    p = _path()
    if p.exists():
        p.unlink()
