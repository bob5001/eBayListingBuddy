"""
api/taxonomy.py — Category aspects with local JSON cache.

Fetches required/recommended aspects for an eBay category and caches
results to avoid repeated API calls. Cache lives in ./taxonomy_cache/.
"""

from __future__ import annotations

import json
from pathlib import Path

from api.client import EBayClient
from config.settings import get_config


def _cache_path(category_id: str) -> Path:
    cfg = get_config()
    cfg.taxonomy_cache_dir.mkdir(exist_ok=True)
    return cfg.taxonomy_cache_dir / f"{category_id}.json"


def get_category_aspects(category_id: str, force_refresh: bool = False) -> dict:
    """
    Returns aspects for a category.
    Structure: {"required": [...], "recommended": [...], "optional": [...]}
    Each item: {"localizedAspectName": str, "aspectConstraint": {...}}
    """
    cache = _cache_path(category_id)
    if cache.exists() and not force_refresh:
        return json.loads(cache.read_text())

    client = EBayClient()
    cfg = get_config()
    resp = client.get(
        f"/commerce/taxonomy/v1/category_tree/0/get_item_aspects_for_category",
        params={"category_id": category_id},
    )

    aspects = resp.get("aspects", [])
    grouped = {"required": [], "recommended": [], "optional": []}
    for a in aspects:
        usage = a.get("aspectConstraint", {}).get("aspectUsage", "OPTIONAL").upper()
        key = usage.lower() if usage in ("REQUIRED", "RECOMMENDED") else "optional"
        grouped[key].append(a)

    cache.write_text(json.dumps(grouped, indent=2))
    return grouped


def required_aspects(category_id: str) -> list[str]:
    return [
        a["localizedAspectName"]
        for a in get_category_aspects(category_id).get("required", [])
    ]
