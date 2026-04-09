"""
Agent 2b: Text Search (DuckDuckGo)

Uses DuckDuckGo's instant answer / search API to look up the part name
the user typed. No scraping — uses the DDG JSON endpoint.
More reliable than visual search for parts with known names.

Input:  SessionState with status="search_pending" and search_type="text"
        (or called directly with a query string)
Output: SessionState with status="search_done", search_results populated
"""

from __future__ import annotations

import urllib.parse

import requests

from agents.agent_1_intake import load_session, save_session
from config.settings import Status
from models import SearchResult

DDG_URL = "https://api.duckduckgo.com/"


def search(query: str) -> SearchResult:
    """
    Search DuckDuckGo for the query. Returns top result name + raw snippets.
    Falls back gracefully on network failure.
    """
    if not query.strip():
        return SearchResult(name="", source="text", raw_results=[])

    try:
        resp = requests.get(
            DDG_URL,
            params={"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"},
            timeout=10,
            headers={"User-Agent": "eBayListingBuddy/0.1"},
        )
        resp.raise_for_status()
        data = resp.json()

        results = []

        # Instant answer
        if data.get("AbstractText"):
            results.append(data["AbstractText"][:120])

        # Related topics
        for topic in data.get("RelatedTopics", [])[:5]:
            text = topic.get("Text", "") or topic.get("Name", "")
            if text:
                results.append(text[:120])

        # Fall back to the query itself as the name if DDG returned nothing useful
        name = data.get("Heading") or (results[0] if results else query)

        print(f"  [agent 2b] Text search for '{query}': {len(results)} result(s)")
        return SearchResult(
            name=name,
            source="text",
            confidence=0.8 if results else 0.4,
            raw_results=results[:6],
        )

    except Exception as e:
        print(f"  [agent 2b] Text search failed ({e}). Using query as name.")
        return SearchResult(name=query, source="text", raw_results=[])


def main(sku: str, query: str | None = None) -> None:
    state = load_session(sku)
    q = query or state.item_name_hint
    result = search(q)
    state.search_results = result
    state.status = Status.SEARCH_DONE
    save_session(state)
