"""api/account.py — Business policy lookups."""

from __future__ import annotations

from api.client import EBayClient
from config.settings import get_config


def list_fulfillment_policies() -> list[dict]:
    cfg = get_config()
    resp = EBayClient().get(
        "/sell/account/v1/fulfillment_policy",
        params={"marketplace_id": cfg.ebay_marketplace_id},
    )
    return resp.get("fulfillmentPolicies", [])


def list_payment_policies() -> list[dict]:
    cfg = get_config()
    resp = EBayClient().get(
        "/sell/account/v1/payment_policy",
        params={"marketplace_id": cfg.ebay_marketplace_id},
    )
    return resp.get("paymentPolicies", [])


def list_return_policies() -> list[dict]:
    cfg = get_config()
    resp = EBayClient().get(
        "/sell/account/v1/return_policy",
        params={"marketplace_id": cfg.ebay_marketplace_id},
    )
    return resp.get("returnPolicies", [])


def show_policies() -> None:
    """Print all business policies — useful during setup."""
    print("\n── Fulfillment Policies ──")
    for p in list_fulfillment_policies():
        print(f"  {p['fulfillmentPolicyId']}  {p['name']}")

    print("\n── Payment Policies ──")
    for p in list_payment_policies():
        print(f"  {p['paymentPolicyId']}  {p['name']}")

    print("\n── Return Policies ──")
    for p in list_return_policies():
        print(f"  {p['returnPolicyId']}  {p['name']}")
