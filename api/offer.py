"""api/offer.py — Offer create, publish, and retrieval."""

from __future__ import annotations

from models import Offer
from api.client import EBayClient


def create_offer(offer: Offer) -> str:
    """Create an offer. Returns offerId."""
    resp = EBayClient().post(
        "/sell/inventory/v1/offer",
        body=offer.model_dump(exclude_none=True),
    )
    return resp["offerId"]


def publish_offer(offer_id: str) -> str:
    """Publish an offer. Returns listingId."""
    resp = EBayClient().post(f"/sell/inventory/v1/offer/{offer_id}/publish")
    return resp["listingId"]


def get_offers(sku: str) -> dict:
    return EBayClient().get("/sell/inventory/v1/offer", params={"sku": sku})


def get_active_listings(limit: int = 25) -> dict:
    return EBayClient().get(
        "/sell/inventory/v1/offer",
        params={"limit": limit, "status": "PUBLISHED"},
    )
