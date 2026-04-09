"""
Agent 4b: Holistic Eval

Reads the complete session and checks end-to-end coherence before the
eBay API call. Scope is narrow: does this session cohere?

Checks:
  - Description matches confirmed part identity and condition
  - eBay condition enum matches language in description
  - No inconsistencies between vision notes and description
  - Price is plausible for this part and condition

Output is advisory — issues are surfaced at Gate E, but the human decides.

Input:  SessionState with status="description_done"
Output: SessionState with status="eval_done", eval_result populated
"""

from __future__ import annotations

from agents.agent_1_intake import load_session, save_session
from ai.provider import get_provider
from config.settings import Status
from models import EvalResult


def main(sku: str) -> None:
    state = load_session(sku)

    if not state.description:
        raise RuntimeError(f"Session {sku} has no description (Agent 4 not completed).")

    print("  [agent 4b] Running holistic eval...")
    provider = get_provider()

    # Pass the relevant session fields — strip raw images (too large)
    session_snapshot = {
        "sku": state.sku,
        "item_name_hint": state.item_name_hint,
        "search_results": state.search_results.model_dump() if state.search_results else None,
        "confirmed": state.confirmed.model_dump() if state.confirmed else None,
        "vision_result": state.vision_result.model_dump() if state.vision_result else None,
        "description": state.description,
    }

    result: EvalResult = provider.eval_listing(session_snapshot)

    state.eval_result = result
    state.status = Status.EVAL_DONE
    save_session(state)

    status_str = "PASSED" if result.passed else "FLAGGED"
    print(f"  [agent 4b] Eval {status_str}: {result.summary}")
    if result.issues:
        for issue in result.issues:
            print(f"  [agent 4b] Issue: {issue}")
    if result.warnings:
        for w in result.warnings:
            print(f"  [agent 4b] Warning: {w}")
