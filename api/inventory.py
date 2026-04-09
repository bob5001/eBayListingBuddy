"""api/inventory.py — InventoryItem API calls."""

from __future__ import annotations

from models import InventoryItem
from api.client import EBayClient


def create_or_replace_inventory_item(sku: str, item: InventoryItem) -> None:
    client = EBayClient()
    client.put(
        f"/sell/inventory/v1/inventory_item/{sku}",
        body=item.model_dump(exclude_none=True),
        extra_headers={"Content-Language": "en-US"},
    )


def get_inventory_item(sku: str) -> dict:
    return EBayClient().get(f"/sell/inventory/v1/inventory_item/{sku}")


def get_inventory_items(limit: int = 25, offset: int = 0) -> dict:
    return EBayClient().get(
        "/sell/inventory/v1/inventory_item",
        params={"limit": limit, "offset": offset},
    )
