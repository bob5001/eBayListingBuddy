"""
config/settings.py — Shared constants, status values, and environment loading.
"""

from __future__ import annotations
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


# ── Session status constants ──────────────────────────────────────────────────

class Status:
    CREATED             = "created"
    SEARCH_PENDING      = "search_pending"
    SEARCH_DONE         = "search_done"
    VISION_PENDING      = "vision_pending"
    VISION_DONE         = "vision_done"
    DESCRIPTION_PENDING = "description_pending"
    DESCRIPTION_DONE    = "description_done"
    EVAL_PENDING        = "eval_pending"
    EVAL_DONE           = "eval_done"
    SUBMISSION_PENDING  = "submission_pending"
    PUBLISHED           = "published"
    FAILED              = "failed"


# ── eBay endpoint maps ────────────────────────────────────────────────────────

EBAY_BASE_URLS = {
    "sandbox":    "https://api.sandbox.ebay.com",
    "production": "https://api.ebay.com",
}

EBAY_AUTH_URLS = {
    "sandbox":    "https://auth.sandbox.ebay.com/oauth2/authorize",
    "production": "https://auth.ebay.com/oauth2/authorize",
}

EBAY_TOKEN_URLS = {
    "sandbox":    "https://api.sandbox.ebay.com/identity/v1/oauth2/token",
    "production": "https://api.ebay.com/identity/v1/oauth2/token",
}

OAUTH_SCOPES = [
    "https://api.ebay.com/oauth/api_scope/sell.inventory",
    "https://api.ebay.com/oauth/api_scope/sell.account",
    "https://api.ebay.com/oauth/api_scope/sell.fulfillment",
]


# ── Config dataclass ──────────────────────────────────────────────────────────

@dataclass
class Config:
    # eBay environment
    ebay_environment:         str  = field(default_factory=lambda: os.getenv("EBAY_ENVIRONMENT", "sandbox"))

    # Production keyset
    ebay_app_id:              str  = field(default_factory=lambda: os.getenv("EBAY_APP_ID", ""))
    ebay_cert_id:             str  = field(default_factory=lambda: os.getenv("EBAY_CERT_ID", ""))
    ebay_dev_id:              str  = field(default_factory=lambda: os.getenv("EBAY_DEV_ID", ""))

    # Sandbox keyset
    ebay_sandbox_app_id:      str  = field(default_factory=lambda: os.getenv("EBAY_SANDBOX_APP_ID", ""))
    ebay_sandbox_cert_id:     str  = field(default_factory=lambda: os.getenv("EBAY_SANDBOX_CERT_ID", ""))
    ebay_sandbox_dev_id:      str  = field(default_factory=lambda: os.getenv("EBAY_SANDBOX_DEV_ID", ""))

    # OAuth
    ebay_redirect_uri:        str  = field(default_factory=lambda: os.getenv("EBAY_REDIRECT_URI", "http://localhost:8080/callback"))
    ebay_token_path:          Path = field(default_factory=lambda: Path(os.getenv("EBAY_TOKEN_PATH", "./tokens.json")))

    # Business policies
    ebay_fulfillment_policy_id: str = field(default_factory=lambda: os.getenv("EBAY_FULFILLMENT_POLICY_ID", ""))
    ebay_payment_policy_id:     str = field(default_factory=lambda: os.getenv("EBAY_PAYMENT_POLICY_ID", ""))
    ebay_return_policy_id:      str = field(default_factory=lambda: os.getenv("EBAY_RETURN_POLICY_ID", ""))
    ebay_merchant_location_key: str = field(default_factory=lambda: os.getenv("EBAY_MERCHANT_LOCATION_KEY", ""))
    ebay_marketplace_id:        str = field(default_factory=lambda: os.getenv("EBAY_MARKETPLACE_ID", "EBAY_US"))

    # AI
    ai_provider:              str  = field(default_factory=lambda: os.getenv("AI_PROVIDER", "anthropic"))
    vision_model:             str  = field(default_factory=lambda: os.getenv("VISION_MODEL", "claude-sonnet-4-6"))
    description_model:        str  = field(default_factory=lambda: os.getenv("DESCRIPTION_MODEL", "claude-sonnet-4-6"))
    anthropic_api_key:        str  = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))
    ollama_base_url:          str  = field(default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))

    # Storage
    sessions_dir:             Path = field(default_factory=lambda: Path(os.getenv("SESSIONS_DIR", "./sessions")))
    taxonomy_cache_dir:       Path = field(default_factory=lambda: Path("./taxonomy_cache"))

    # ── Derived properties ────────────────────────────────────────────────────

    @property
    def active_app_id(self) -> str:
        return self.ebay_sandbox_app_id if self.ebay_environment == "sandbox" else self.ebay_app_id

    @property
    def active_cert_id(self) -> str:
        return self.ebay_sandbox_cert_id if self.ebay_environment == "sandbox" else self.ebay_cert_id

    @property
    def base_url(self) -> str:
        return EBAY_BASE_URLS[self.ebay_environment]

    @property
    def auth_url(self) -> str:
        return EBAY_AUTH_URLS[self.ebay_environment]

    @property
    def token_url(self) -> str:
        return EBAY_TOKEN_URLS[self.ebay_environment]

    def has_ebay_credentials(self) -> bool:
        return bool(self.active_app_id and self.active_cert_id)

    def has_ai_credentials(self) -> bool:
        if self.ai_provider == "anthropic":
            return bool(self.anthropic_api_key)
        return True  # ollama has no key; openai checked separately


_config: Config | None = None


def get_config() -> Config:
    global _config
    if _config is None:
        _config = Config()
    return _config
