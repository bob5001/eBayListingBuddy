"""
Agent 5: eBay Submission

Builds eBay API objects from session data, then:
  1. createOrReplaceInventoryItem
  2. createOffer
  3. setCompatibility (fitment)
  4. publishOffer → listingId

Checks eBay credentials are configured before starting.
On success, writes listingId to session and sets status="published".

Input:  SessionState with status="eval_done"
Output: SessionState with status="published", listing_id set
"""

from __future__ import annotations

from agents.agent_1_intake import load_session, save_session
from api.compatibility import build_compatibility, set_compatibility
from api.inventory import create_or_replace_inventory_item
from api.offer import create_offer, publish_offer
from config.settings import Status, get_config
from models import (
    ConfirmedListing,
    InventoryItem,
    InventoryItemProduct,
    ListingPolicies,
    Offer,
    Price,
    PricingSummary,
)


def _build_inventory_item(confirmed: ConfirmedListing, description: str) -> InventoryItem:
    return InventoryItem(
        condition=confirmed.condition.value,
        conditionDescription=confirmed.condition_description or None,
        product=InventoryItemProduct(
            title=confirmed.title,
            description=description,
            aspects={
                "Brand":            [confirmed.make],
                "Compatible Make":  [confirmed.make],
                "Compatible Model": [confirmed.model_name],
                "Compatible Year":  [confirmed.year_range],
                "Manufacturer Part Number": ["Does Not Apply"],
            },
            brand=confirmed.make or None,
            mpn="Does Not Apply",
            imageUrls=[],  # placeholder — image hosting added in Phase 2
        ),
    )


def _build_offer(sku: str, confirmed: ConfirmedListing) -> Offer:
    cfg = get_config()
    policies = None
    if cfg.ebay_fulfillment_policy_id:
        policies = ListingPolicies(
            fulfillmentPolicyId=cfg.ebay_fulfillment_policy_id,
            paymentPolicyId=cfg.ebay_payment_policy_id,
            returnPolicyId=cfg.ebay_return_policy_id,
        )
    return Offer(
        sku=sku,
        marketplaceId=cfg.ebay_marketplace_id,
        format="FIXED_PRICE",
        availableQuantity=1,
        listingDuration="GTC",
        merchantLocationKey=cfg.ebay_merchant_location_key or None,
        pricingSummary=PricingSummary(
            price=Price(value=f"{confirmed.price:.2f}", currency=confirmed.currency)
        ),
        listingPolicies=policies,
    )


def main(sku: str) -> None:
    cfg = get_config()

    if not cfg.has_ebay_credentials():
        print(
            "\n  [agent 5] eBay credentials not configured.\n"
            "  Fill in EBAY_APP_ID / EBAY_CERT_ID (or sandbox equivalents) in .env,\n"
            "  then run: python run_pipeline.py auth\n"
        )
        return

    state = load_session(sku)
    if not state.confirmed or not state.description:
        raise RuntimeError(f"Session {sku} is not ready for submission.")

    confirmed = state.confirmed

    print("  [agent 5] Creating inventory item...")
    item = _build_inventory_item(confirmed, state.description)
    create_or_replace_inventory_item(sku, item)

    print("  [agent 5] Creating offer...")
    offer = _build_offer(sku, confirmed)
    offer_id = create_offer(offer)
    state.offer_id = offer_id

    print("  [agent 5] Setting vehicle compatibility...")
    try:
        compatibility = build_compatibility(
            confirmed.make, confirmed.model_name, confirmed.year_range
        )
        set_compatibility(sku, compatibility)
    except Exception as e:
        print(f"  [agent 5] Compatibility set failed (non-fatal): {e}")

    print("  [agent 5] Publishing offer...")
    listing_id = publish_offer(offer_id)
    state.listing_id = listing_id
    state.status = Status.PUBLISHED
    save_session(state)

    print(f"\n  [agent 5] Listed! eBay item number: {listing_id}")
