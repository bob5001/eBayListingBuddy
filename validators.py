"""
validators.py — Deterministic validation functions.

Run before each gate. No models, no API calls — pure logic.
Hard failures raise ValidationError; soft failures return warnings.
"""

from __future__ import annotations

from pathlib import Path


class ValidationError(Exception):
    pass


# ── Gate A: before identification ─────────────────────────────────────────────

def validate_images_present(image_paths: list[str]) -> None:
    if not image_paths:
        raise ValidationError("At least one image is required to proceed.")
    missing = [p for p in image_paths if not Path(p).exists()]
    if missing:
        raise ValidationError(f"Image file(s) not found: {', '.join(missing)}")


# ── Gate C: before confirming listing data ────────────────────────────────────

VALID_CONDITIONS = {
    "NEW", "LIKE_NEW", "NEW_OTHER", "NEW_WITH_DEFECTS",
    "MANUFACTURER_REFURBISHED", "SELLER_REFURBISHED",
    "USED_EXCELLENT", "USED_VERY_GOOD", "USED_GOOD",
    "USED_ACCEPTABLE", "FOR_PARTS_OR_NOT_WORKING",
}

def validate_confirmed_listing(data: dict) -> list[str]:
    """Returns list of warning strings. Raises ValidationError on hard failures."""
    warnings = []

    title = data.get("title", "")
    if not title:
        raise ValidationError("Title is required.")
    if len(title) > 80:
        raise ValidationError(f"Title exceeds 80 characters ({len(title)}).")

    condition = data.get("condition", "")
    if condition not in VALID_CONDITIONS:
        raise ValidationError(f"Invalid condition '{condition}'. Must be one of: {', '.join(sorted(VALID_CONDITIONS))}")

    price = data.get("price", 0)
    if not price or float(price) <= 0:
        raise ValidationError("Price must be greater than 0.")

    if not data.get("make"):
        warnings.append("Make is empty — fitment aspects will be incomplete.")
    if not data.get("model_name"):
        warnings.append("Model is empty — fitment aspects will be incomplete.")
    if not data.get("year_range"):
        warnings.append("Year range is empty — buyers search by year.")

    return warnings


# ── Gate D: after description is generated ────────────────────────────────────

CONDITION_KEYWORDS = {
    "NEW": ["new", "unused", "never installed"],
    "LIKE_NEW": ["like new", "excellent", "near mint"],
    "USED_EXCELLENT": ["excellent", "minimal wear", "very clean"],
    "USED_VERY_GOOD": ["very good", "light wear", "minor wear"],
    "USED_GOOD": ["good", "normal wear", "used"],
    "USED_ACCEPTABLE": ["acceptable", "heavy wear", "significant wear", "rough"],
    "FOR_PARTS_OR_NOT_WORKING": ["parts", "not working", "as-is", "for parts"],
}

def validate_description(description: str, condition: str = "") -> list[str]:
    """Returns warnings. Raises ValidationError on hard failures."""
    warnings = []

    if not description or not description.strip():
        raise ValidationError("Description cannot be empty.")
    if len(description) > 4000:
        raise ValidationError(f"Description exceeds 4000 characters ({len(description)}).")
    if len(description) < 100:
        warnings.append(f"Description is very short ({len(description)} chars) — consider expanding.")

    if condition and condition in CONDITION_KEYWORDS:
        desc_lower = description.lower()
        keywords = CONDITION_KEYWORDS[condition]
        if not any(kw in desc_lower for kw in keywords):
            warnings.append(
                f"Description may not reflect condition '{condition}' — "
                f"expected language like: {', '.join(keywords[:3])}"
            )

    return warnings


# ── Gate E: before eBay submission ────────────────────────────────────────────

def validate_submission_ready(session: dict) -> list[str]:
    """Returns warnings. Raises ValidationError on hard failures."""
    warnings = []

    if not session.get("confirmed"):
        raise ValidationError("No confirmed listing data in session.")
    if not session.get("description"):
        raise ValidationError("No description in session.")
    if not session.get("images"):
        raise ValidationError("No images in session.")

    confirmed = session["confirmed"]
    if isinstance(confirmed, dict):
        if not confirmed.get("title"):
            raise ValidationError("Confirmed listing is missing title.")
        if float(confirmed.get("price", 0)) <= 0:
            raise ValidationError("Price must be greater than 0.")

    if not session.get("eval_result"):
        warnings.append("Eval agent did not run — proceeding without holistic check.")
    elif isinstance(session.get("eval_result"), dict):
        issues = session["eval_result"].get("issues", [])
        if issues:
            warnings.extend([f"Eval issue: {i}" for i in issues])

    return warnings
