"""
models.py — Pydantic models for eBayListingBuddy.

Covers:
- Session state (queue entry written to sessions/{sku}/session.json)
- AI pipeline outputs (VisionResult, SearchResult, EvalResult)
- Human-confirmed listing data (ConfirmedListing)
- eBay API request shapes (InventoryItem, Offer, ProductCompatibility)
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# ── Enums ─────────────────────────────────────────────────────────────────────

class ConditionEnum(str, Enum):
    NEW                      = "NEW"
    LIKE_NEW                 = "LIKE_NEW"
    NEW_OTHER                = "NEW_OTHER"
    NEW_WITH_DEFECTS         = "NEW_WITH_DEFECTS"
    MANUFACTURER_REFURBISHED = "MANUFACTURER_REFURBISHED"
    SELLER_REFURBISHED       = "SELLER_REFURBISHED"
    USED_EXCELLENT           = "USED_EXCELLENT"
    USED_VERY_GOOD           = "USED_VERY_GOOD"
    USED_GOOD                = "USED_GOOD"
    USED_ACCEPTABLE          = "USED_ACCEPTABLE"
    FOR_PARTS_OR_NOT_WORKING = "FOR_PARTS_OR_NOT_WORKING"


# ── AI pipeline models ────────────────────────────────────────────────────────

class SearchResult(BaseModel):
    name: str
    source: str                    # "visual" | "text"
    confidence: Optional[float] = None
    raw_results: list[str] = []


class VisionResult(BaseModel):
    part_type: str
    confidence: float = 0.0
    probable_fitment: dict[str, Any] = {}
    condition: dict[str, Any] = {}    # keys: overall (str), notes (list[str])
    identifiers: dict[str, Any] = {}  # casting_numbers, oem_markings, etc.
    raw_notes: str = ""               # unparsed text if JSON extraction failed


class EvalResult(BaseModel):
    passed: bool
    issues: list[str] = []           # hard problems — shown prominently at Gate E
    warnings: list[str] = []         # soft concerns — shown but don't block
    summary: str = ""


# ── Human-confirmed data (after Gate C) ───────────────────────────────────────

class ConfirmedListing(BaseModel):
    title: str = Field(max_length=80)
    part_type: str
    make: str
    model_name: str                  # "model" is a reserved word in Pydantic v1
    year_range: str
    condition: ConditionEnum
    condition_description: str = Field(default="", max_length=1000)
    price: float
    currency: str = "USD"
    additional_fitment: str = ""     # extra fitment notes beyond make/model/year
    seller_notes: str = ""


# ── eBay API shapes ───────────────────────────────────────────────────────────

class Price(BaseModel):
    value: str
    currency: str = "USD"


class Weight(BaseModel):
    value: float
    unit: str = "OUNCE"  # POUND | OUNCE | KILOGRAM | GRAM


class Dimensions(BaseModel):
    height: float = 0.0
    length: float = 0.0
    width: float = 0.0
    unit: str = "INCH"   # INCH | FEET | CENTIMETER | METER


class PackageWeightAndSize(BaseModel):
    weight: Weight
    dimensions: Optional[Dimensions] = None
    packageType: str = "PACKAGE_THICK_ENVELOPE"


class InventoryItemProduct(BaseModel):
    title: str
    description: str
    aspects: dict[str, list[str]] = {}
    brand: Optional[str] = None
    mpn: Optional[str] = None
    imageUrls: list[str] = []


class InventoryItem(BaseModel):
    availability: dict[str, Any] = Field(
        default_factory=lambda: {"shipToLocationAvailability": {"quantity": 1}}
    )
    condition: str = "USED_GOOD"
    conditionDescription: Optional[str] = None
    packageWeightAndSize: Optional[PackageWeightAndSize] = None
    product: InventoryItemProduct


class BestOfferTerms(BaseModel):
    bestOfferEnabled: bool = True
    autoAcceptPrice: Optional[Price] = None
    autoDeclinePrice: Optional[Price] = None


class ListingPolicies(BaseModel):
    fulfillmentPolicyId: str
    paymentPolicyId: str
    returnPolicyId: str
    bestOfferTerms: Optional[BestOfferTerms] = None


class PricingSummary(BaseModel):
    price: Price


class Offer(BaseModel):
    sku: str
    marketplaceId: str = "EBAY_US"
    format: str = "FIXED_PRICE"
    availableQuantity: int = 1
    categoryId: Optional[str] = None
    listingDuration: str = "GTC"
    merchantLocationKey: Optional[str] = None
    pricingSummary: PricingSummary
    listingPolicies: Optional[ListingPolicies] = None
    listingDescription: Optional[str] = None  # overrides product.description if set


class CompatibilityEntry(BaseModel):
    compatibilityProperties: dict[str, str]  # e.g. {"Make": "BMW", "Model": "R75/5", "Year": "1972"}


class ProductCompatibility(BaseModel):
    compatibilities: list[CompatibilityEntry]


# ── Session state (session.json) ──────────────────────────────────────────────

class SessionState(BaseModel):
    sku: str
    status: str
    item_name_hint: str = ""
    notes: str = ""
    images: list[str] = []           # filenames relative to sessions/{sku}/images/
    created_at: str = ""

    # Populated by agents as pipeline progresses
    search_results: Optional[SearchResult] = None
    confirmed: Optional[ConfirmedListing] = None
    vision_result: Optional[VisionResult] = None
    description: Optional[str] = None
    eval_result: Optional[EvalResult] = None
    offer_id: Optional[str] = None
    listing_id: Optional[str] = None
    error: Optional[str] = None
