"""
api/client.py — Base eBay HTTP client.

Injects authorization header, handles sandbox/production URL switching,
and surfaces eBay error bodies on non-2xx responses.
"""

from __future__ import annotations

from typing import Any

import requests

from auth.oauth import get_valid_access_token
from config.settings import get_config


class EBayAPIError(Exception):
    def __init__(self, status_code: int, body: Any):
        self.status_code = status_code
        self.body = body
        errors = body.get("errors", []) if isinstance(body, dict) else []
        msg = "; ".join(e.get("message", str(e)) for e in errors) or str(body)
        super().__init__(f"eBay API {status_code}: {msg}")


class EBayClient:
    def __init__(self):
        cfg = get_config()
        if not cfg.has_ebay_credentials():
            raise RuntimeError(
                "eBay credentials not configured. Fill in .env "
                f"({'sandbox' if cfg.ebay_environment == 'sandbox' else 'production'} keyset) "
                "and run `python run_pipeline.py auth`."
            )
        self._base_url = cfg.base_url
        self._session = requests.Session()

    def _headers(self, extra: dict | None = None) -> dict:
        headers = {
            "Authorization": f"Bearer {get_valid_access_token()}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if extra:
            headers.update(extra)
        return headers

    def get(self, path: str, params: dict | None = None) -> Any:
        resp = self._session.get(
            f"{self._base_url}{path}",
            headers=self._headers(),
            params=params,
            timeout=30,
        )
        return self._handle(resp)

    def put(self, path: str, body: dict, extra_headers: dict | None = None) -> Any:
        resp = self._session.put(
            f"{self._base_url}{path}",
            headers=self._headers(extra_headers),
            json=body,
            timeout=30,
        )
        return self._handle(resp)

    def post(self, path: str, body: dict | None = None) -> Any:
        resp = self._session.post(
            f"{self._base_url}{path}",
            headers=self._headers(),
            json=body or {},
            timeout=30,
        )
        return self._handle(resp)

    def delete(self, path: str) -> Any:
        resp = self._session.delete(
            f"{self._base_url}{path}",
            headers=self._headers(),
            timeout=30,
        )
        return self._handle(resp)

    @staticmethod
    def _handle(resp: requests.Response) -> Any:
        if resp.status_code in (200, 201, 204):
            if resp.content:
                return resp.json()
            return {}
        try:
            body = resp.json()
        except Exception:
            body = {"raw": resp.text}
        raise EBayAPIError(resp.status_code, body)
