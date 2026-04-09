"""
intake_app.py — Web intake form for eBayListingBuddy.
Run: python intake_app.py
Opens: http://localhost:5001
"""

import os
import json
import uuid
from datetime import datetime
from pathlib import Path
from flask import Flask, request, render_template, flash, redirect, url_for

app = Flask(__name__, template_folder="web/templates")
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-secret-change-in-prod")

SESSIONS_DIR = Path("sessions")
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".tiff"}


def _make_sku(item_name: str) -> str:
    """Generate a human-readable SKU slug from item name + timestamp."""
    ts = datetime.now().strftime("%Y%m%d%H%M")
    if item_name.strip():
        slug = item_name.strip().lower()
        slug = "".join(c if c.isalnum() else "-" for c in slug)
        slug = "-".join(p for p in slug.split("-") if p)[:40]
        return f"{slug}-{ts}"
    return f"item-{ts}-{uuid.uuid4().hex[:6]}"


@app.route("/", methods=["GET"])
def index():
    return render_template("intake.html", session_sku=None)


@app.route("/", methods=["POST"])
def create_session():
    photos = request.files.getlist("photos")
    photos = [p for p in photos if p.filename]

    if not photos:
        flash("At least one photo is required.", "error")
        return render_template("intake.html", session_sku=None)

    # Validate extensions
    bad = [p.filename for p in photos if Path(p.filename).suffix.lower() not in ALLOWED_EXTENSIONS]
    if bad:
        flash(f"Unsupported file type(s): {', '.join(bad)}", "error")
        return render_template("intake.html", session_sku=None)

    item_name = request.form.get("item_name", "").strip()
    notes = request.form.get("notes", "").strip()
    sku = _make_sku(item_name)

    session_dir = SESSIONS_DIR / sku / "images"
    session_dir.mkdir(parents=True, exist_ok=True)

    saved_images = []
    for photo in photos:
        ext = Path(photo.filename).suffix.lower()
        dest = session_dir / photo.filename
        photo.save(dest)
        saved_images.append(photo.filename)

    session_data = {
        "sku": sku,
        "status": "created",
        "item_name_hint": item_name,
        "notes": notes,
        "images": saved_images,
        "created_at": datetime.now().isoformat(),
        "search_results": None,
        "confirmed": None,
        "vision_result": None,
        "description": None,
        "listing_id": None,
    }

    session_json = SESSIONS_DIR / sku / "session.json"
    with open(session_json, "w") as f:
        json.dump(session_data, f, indent=2)

    return render_template("intake.html", session_sku=sku)


if __name__ == "__main__":
    SESSIONS_DIR.mkdir(exist_ok=True)
    app.run(host="127.0.0.1", port=5001, debug=True)
