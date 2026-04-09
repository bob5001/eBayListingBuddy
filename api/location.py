"""api/location.py — Inventory location management."""

from __future__ import annotations

from api.client import EBayClient


def create_inventory_location(key: str, name: str, address: dict) -> None:
    """
    address format:
      {"addressLine1": "...", "city": "...", "stateOrProvince": "CA",
       "postalCode": "90210", "country": "US"}
    """
    EBayClient().post(
        f"/sell/inventory/v1/inventory_location/{key}",
        body={
            "location": {"address": address},
            "name": name,
            "merchantLocationStatus": "ENABLED",
            "locationTypes": ["STORE"],
        },
    )


def list_inventory_locations() -> list[dict]:
    resp = EBayClient().get("/sell/inventory/v1/inventory_location")
    return resp.get("locations", [])
