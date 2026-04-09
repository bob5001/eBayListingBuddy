# eBay Listing Automation — scope.md

## Problem Statement

Creating eBay listings manually is tedious and repetitive — photographing parts, writing descriptions, setting categories, configuring shipping. A programmatic interface to eBay's listing APIs would eliminate friction, enable templated listings, and use vision + language models to auto-identify parts and write descriptions with human confirmation.

---

## Pipeline Architecture

The tool is a multi-agent pipeline modelled on socmedpipeline-working: numbered stateless agent modules, a JSON session queue as shared state, and explicit QC gates between stages. Each agent filters sessions by input status, does work, and writes output status.

### Entry Point: Web Intake Form

A minimal local Flask page (`intake_app.py`) is the pipeline's entry point. Human navigates to `http://localhost:5001`, fills in:

- **Item Name** — optional hint (e.g. "BMW R75/5 fuel tank"). Used to seed the search if visual search fails or user prefers text search.
- **Notes** — free-form reference notes for the session (not published).
- **Photos** — file upload, required, accepts multiple images.

On submit, Agent 1 runs: creates `sessions/{sku}/`, copies images, writes initial `session.json`.

### Full Pipeline Flow

```
[Web Intake Form]  →  Agent 1: Intake
                            │
                            ▼
                    ┌── GATE A: Identification method ──┐
                    │  Model briefly describes images   │
                    │  "Looks like a vintage fuel tank" │
                    │  Visual search  /  Text search    │
                    └──────────┬──────────┬─────────────┘
                               │          │
                   Agent 2a:   │          │  Agent 2b:
                  Visual Search│          │  Text Search
                 (Playwright + │          │  (DuckDuckGo)
                  Google Lens) │          │
                               └────┬─────┘
                                    │
                            GATE B: Search results
                            "Found: BMW R75/5 Fuel Tank
                             Happy? [Y/n/more context]"
                                    │
                                    ▼
                            Agent 3: Vision Analysis
                            Condition / markings / wear
                                    │
                            GATE C: Full confirmation
                            Identity · fitment · price
                                    │
                                    ▼
                            Agent 4: Description Writer
                            LLM → HTML ≤4000 chars
                                    │
                            GATE D: Description review
                            "Use this? [Y/n/edit]"
                                    │
                                    ▼
                            Agent 5: eBay Submission
                            createItem → createOffer
                            → setCompatibility → publish
                                    │
                            GATE E: Publish confirmation
                            "Publish listing? [Y/n]"
                                    │
                                    ▼
                                listingId
```

### Session Status Values

```
created → search_pending → search_done → vision_pending → vision_done
→ description_pending → description_done → submission_pending → published
```

---

## eBay Inventory API — Actual Field Mappings

The Inventory API uses a two-object model: **InventoryItem** (the product) and **Offer** (the listing configuration). A third call, **publishOffer**, makes it live.

### Step 1: `PUT /sell/inventory/v1/inventory_item/{sku}`

Creates/replaces the product record. Required headers: `Content-Language: en-US`, `Content-Type: application/json`. OAuth scope: `sell.inventory`.

```json
{
  "availability": {
    "shipToLocationAvailability": {
      "quantity": 1
    }
  },
  "condition": "USED",
  "conditionDescription": "string",
  "packageWeightAndSize": {
    "dimensions": { "height": 0.0, "length": 0.0, "width": 0.0, "unit": "INCH" },
    "packageType": "LETTER",
    "weight": { "value": 0.0, "unit": "OUNCE" }
  },
  "product": {
    "title": "string",
    "description": "string",
    "aspects": {
      "Brand": ["BMW"],
      "Type": ["Tank"],
      "Compatible Make": ["BMW"],
      "Compatible Model": ["R75/5"],
      "Compatible Year": ["1972"],
      "Manufacturer Part Number": ["Does Not Apply"],
      "Country/Region of Manufacture": ["Germany"]
    },
    "brand": "string",
    "mpn": "string",
    "imageUrls": ["https://..."]
  }
}
```

### Step 2: `POST /sell/inventory/v1/offer`

```json
{
  "sku": "string",
  "marketplaceId": "EBAY_US",
  "format": "FIXED_PRICE",
  "availableQuantity": 1,
  "categoryId": "string",
  "listingDuration": "GTC",
  "merchantLocationKey": "string",
  "pricingSummary": {
    "price": { "value": "49.99", "currency": "USD" }
  },
  "listingPolicies": {
    "fulfillmentPolicyId": "string",
    "paymentPolicyId": "string",
    "returnPolicyId": "string",
    "bestOfferTerms": {
      "bestOfferEnabled": true,
      "autoAcceptPrice": { "value": "45.00", "currency": "USD" },
      "autoDeclinePrice": { "value": "25.00", "currency": "USD" }
    }
  }
}
```

### Step 3: `POST /sell/inventory/v1/offer/{offerId}/publish`

No body. Returns `listingId`.

### Product Compatibility API

`PUT /sell/inventory/v1/inventory_item/{sku}/product_compatibility`

Creates a "fits these vehicles" list — critical for motorcycle parts.

---

## AI Description Pipeline

### Step 1: Search Identification (Agents 2a / 2b)

Two paths, chosen at Gate A:

**Visual search (Agent 2a):** Playwright headless Chrome uploads photo to Google Lens, scrapes top results. Best-effort — graceful fallback to text search if Lens is blocked.

**Text search (Agent 2b):** User types a name at Gate A. DuckDuckGo JSON API (no scraping) returns top results for confirmation at Gate B.

Output: `{name, source, confidence, raw_results[]}`

### Step 2: Vision Analysis (Agent 3)

Feed confirmed name + photos to vision model. Prompt asks:
- Condition assessment (scratches, dents, patina, missing pieces)
- Notable identifiers (casting numbers, OEM markings, paint codes)
- Probable fitment if not already confirmed

Output:
```json
{
  "part_type": "Fuel Tank",
  "confidence": 0.92,
  "probable_fitment": { "make": "BMW", "model": "R75/5", "year_range": "1970-1973" },
  "condition": {
    "overall": "USED_GOOD",
    "notes": ["Surface scratches on right side", "Original Toaster-style paint"]
  },
  "identifiers": { "casting_numbers": "2 002 102 015" }
}
```

### Step 3: Description Generation (Agent 4)

Confirmed data + photos → LLM → HTML string ready for `product.description`.

```html
<b>BMW R75/5 Toaster Fuel Tank — 1970-1973</b><br><br>
Original fuel tank removed from a running 1972 BMW R75/5...
```

### Model Selection — Provider-Agnostic

All AI calls go through `ai/provider.py`, an abstract interface. Backend selected by `AI_PROVIDER` env var:

| Value | Backend |
|-------|---------|
| `anthropic` (default) | Anthropic SDK — `claude-sonnet-4-6` |
| `ollama` | Local Ollama REST API — model configurable |
| `openai` | OpenAI SDK |

Vision model and description model are separately configurable (`VISION_MODEL`, `DESCRIPTION_MODEL`).

---

## Prerequisites & Setup Sequence

1. **eBay Developer Account** — register at developer.ebay.com
2. **Application keyset** — sandbox first, then production
3. **OAuth 2.0 consent flow** — authorization code grant → user token with `sell.inventory` scope
4. **Business Policies** — opt in via Seller Hub, create via Account API (fulfillment, payment, return)
5. **Inventory Location** — `createInventoryLocation` with physical ship-from address
6. **Category discovery** — `getItemAspectsForCategory` for target categories, cache results

---

## MVP Scope (v0.1) — What's In

- Web intake form (Flask, localhost:5001) — item name + notes + photo upload
- Multi-agent pipeline with QC gates (A through E)
- Two-path identification: visual search (Playwright/Lens) + text search (DuckDuckGo)
- Vision model analysis of parts from photos
- Human-in-the-loop confirmation at every gate
- Provider-agnostic AI layer (Anthropic, Ollama, OpenAI)
- LLM description generation (HTML, ≤4000 chars)
- eBay Inventory API: createItem → createOffer → setCompatibility → publishOffer
- Listing templates (YAML) for common vintage motorcycle part categories
- Local image storage (MVP) — Cloudflare R2 in Phase 2
- Sandbox testing before production

## What's Out (v0.1)

| Feature | Rationale |
|---------|-----------|
| Cloudflare R2 image hosting | Local storage sufficient for MVP |
| Auction-style listings | Fixed price covers 90% of parts sales |
| Bulk/feed upload | Batch via pipeline loop is sufficient |
| Inventory sync / stock management | Single-quantity parts don't need this |
| Order management / fulfillment API | Use eBay seller hub |
| International shipping | Domestic-only for MVP |
| MCP server exposure | Phase 2 |
| Price research via completed listings | Phase 2 |
| Cross-listing (FB Marketplace, Mercari) | Phase 2+ |

---

## Technical Architecture

```
eBayListingBuddy/
├── intake_app.py               # Flask web intake form (localhost:5001)
├── run_pipeline.py             # CLI orchestrator — runs agents, presents gates
├── config/
│   └── settings.py             # Status constants, env loading, shared config
├── agents/
│   ├── agent_1_intake.py       # Create session, copy images
│   ├── agent_2a_visual_search.py   # Playwright + Google Lens
│   ├── agent_2b_text_search.py     # DuckDuckGo text search
│   ├── agent_3_vision.py       # AI part analysis
│   ├── agent_4_description.py  # AI description writer
│   └── agent_5_ebay.py         # eBay API submission
├── ai/
│   └── provider.py             # Model-agnostic AI interface
├── api/
│   ├── client.py               # Base eBay HTTP client + auth
│   ├── inventory.py
│   ├── offer.py
│   ├── compatibility.py
│   ├── account.py
│   ├── location.py
│   └── taxonomy.py
├── auth/
│   ├── oauth.py                # OAuth 2.0 authorization code grant
│   └── token_store.py          # Token persistence + auto-refresh
├── models.py                   # Pydantic models
├── templates/
│   ├── generic-moto-part.yaml
│   ├── engine-drivetrain.yaml
│   ├── body-cosmetic.yaml
│   ├── electrical.yaml
│   └── suspension-brakes.yaml
├── sessions/                   # One subdir per listing session
│   └── {sku}/
│       ├── images/
│       └── session.json
├── .env
├── requirements.txt
└── README.md
```

**Language:** Python 3.11+
**Dependencies:** `requests`, `pydantic`, `click`, `pyyaml`, `python-dotenv`, `anthropic`, `boto3`, `flask`, `playwright`, `beautifulsoup4`

---

## Evaluation Strategy

Two distinct layers — deterministic first, AI where judgment is needed.

### 1. Deterministic Validators (inline, before each gate)

Fast, free, reliable. Run silently before presenting each gate to the human. Hard failures (missing required field, char limit exceeded) raise an error; soft failures (warning) are shown to the user.

| Check | When | Type |
|-------|------|------|
| At least one image present | Gate A | hard |
| Description ≤ 4000 chars | Gate D | hard |
| Title ≤ 80 chars | Gate C | hard |
| ConditionEnum value is valid | Gate C | hard |
| All required eBay fields present | Gate E | hard |
| Price > 0 | Gate C | hard |
| Condition keyword in description text | Gate D | warning |
| Description length > 200 chars | Gate D | warning |
| At least one fitment aspect present | Gate D | warning |

Implemented in `validators.py` — plain functions, no models.

### 2. Holistic Eval Agent (`agent_4b_eval.py`)

Runs once, between Gate D (description approved) and Agent 5 (eBay submission). The scope is narrow: *does this session cohere end-to-end?*

Checks:
- Does the description match the confirmed part identity and condition?
- Does the eBay `condition` enum match the language in the description?
- Are there inconsistencies between vision notes and the description text?
- Does the price seem plausible for this condition and part type?

Output: `EvalResult` with `passed`, `issues[]`, `warnings[]`, and a one-sentence `summary`. Issues are shown at Gate E for human review — the eval is advisory, not a hard block (human is the final authority).

---

## Open Questions

1. **`EBAY_US` vs `EBAY_MOTORS`?** — Test both. Motors may get better visibility for vehicle-specific parts but different fee structure.
2. **Category mapping** — Call `getItemAspectsForCategory` for the 5-10 categories actually used and cache results.
3. **Vision model cost per listing** — Multiple high-res photos × vision pricing. Estimate cost per listing once running.
4. **Image resolution for vision** — Full-res phone photos vs. downscaled? Balance cost against accuracy for reading casting numbers.
5. **Playwright/Lens longevity** — Google actively rate-limits scraping. Monitor and switch to Bing Visual Search API if needed.
