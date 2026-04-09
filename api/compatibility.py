"""api/compatibility.py — Product compatibility (vehicle fitment)."""

from __future__ import annotations

from models import ProductCompatibility
from api.client import EBayClient


def set_compatibility(sku: str, compatibility: ProductCompatibility) -> None:
    """Create or replace the fitment list for an inventory item."""
    EBayClient().put(
        f"/sell/inventory/v1/inventory_item/{sku}/product_compatibility",
        body=compatibility.model_dump(),
        extra_headers={"Content-Language": "en-US"},
    )


def build_compatibility(make: str, model: str, year_range: str) -> ProductCompatibility:
    """
    Build a ProductCompatibility from a year range string like '1970-1973'.
    Expands into one entry per year.
    """
    from models import CompatibilityEntry
    entries = []
    if "-" in year_range:
        try:
            start, end = (int(y.strip()) for y in year_range.split("-", 1))
            for year in range(start, end + 1):
                entries.append(CompatibilityEntry(compatibilityProperties={
                    "Make": make, "Model": model, "Year": str(year),
                }))
        except ValueError:
            pass
    if not entries:
        entries.append(CompatibilityEntry(compatibilityProperties={
            "Make": make, "Model": model, "Year": year_range,
        }))
    return ProductCompatibility(compatibilities=entries)
