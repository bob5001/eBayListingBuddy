"""
Agent 2a: Visual Search (Playwright + Google Lens)

Uploads the first image to Google Lens and scrapes the top result labels.
Best-effort: if Playwright fails or Lens blocks the request, returns an
empty SearchResult so Gate B can route to text search instead.

Input:  SessionState with status="search_pending" and search_type="visual"
Output: SessionState with status="search_done", search_results populated
"""

from __future__ import annotations

import time

from agents.agent_1_intake import load_session, save_session, image_paths_for_session
from config.settings import Status
from models import SearchResult


def search(image_path: str, item_hint: str = "") -> SearchResult:
    """
    Run a Google Lens visual search for the given image.
    Returns SearchResult. On any failure, returns an empty result.
    """
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
    except ImportError:
        print("  [agent 2a] Playwright not installed. Run: playwright install chromium")
        return SearchResult(name="", source="visual", raw_results=[])

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            ctx = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1280, "height": 800},
            )
            page = ctx.new_page()

            # Navigate to Google Images
            page.goto("https://images.google.com", timeout=15000)
            time.sleep(1)

            # Click the camera icon (search by image)
            page.click('[aria-label="Search by image"]', timeout=8000)
            time.sleep(0.5)

            # Upload the file
            with page.expect_file_chooser() as fc_info:
                page.click('text="upload a file"', timeout=8000)
            file_chooser = fc_info.value
            file_chooser.set_files(image_path)

            # Wait for results
            page.wait_for_load_state("networkidle", timeout=20000)
            time.sleep(2)

            # Scrape result labels — Lens puts them in various selectors
            labels = []
            for sel in ["[data-attrid='title']", ".UAiK1e", ".FKF6mc", "h3.LC20lb"]:
                try:
                    els = page.query_selector_all(sel)
                    for el in els[:5]:
                        text = el.inner_text().strip()
                        if text and text not in labels:
                            labels.append(text)
                except Exception:
                    pass

            browser.close()

            top = labels[0] if labels else ""
            if not top and item_hint:
                top = item_hint

            print(f"  [agent 2a] Visual search found: {labels[:3] or '(no results)'}")
            return SearchResult(
                name=top,
                source="visual",
                confidence=0.7 if top else None,
                raw_results=labels[:8],
            )

    except Exception as e:
        print(f"  [agent 2a] Visual search failed ({type(e).__name__}: {e}). Fallback available.")
        return SearchResult(name=item_hint, source="visual", raw_results=[])


def main(sku: str) -> None:
    state = load_session(sku)
    images = image_paths_for_session(state)
    if not images:
        print("  [agent 2a] No images in session.")
        return

    result = search(images[0], state.item_name_hint)
    state.search_results = result
    state.status = Status.SEARCH_DONE
    save_session(state)
