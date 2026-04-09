"""
Agent 4: Description Writer

Uses the AI provider to generate an HTML listing description from the
confirmed listing data and vision result.

Input:  SessionState with status="vision_done" (confirmed at Gate C)
Output: SessionState with status="description_done", description populated
"""

from __future__ import annotations

from agents.agent_1_intake import load_session, save_session
from ai.provider import get_provider
from config.settings import Status


def main(sku: str) -> None:
    state = load_session(sku)

    if not state.confirmed:
        raise RuntimeError(f"Session {sku} has no confirmed listing data (Gate C not completed).")
    if not state.vision_result:
        raise RuntimeError(f"Session {sku} has no vision result (Agent 3 not completed).")

    print("  [agent 4] Generating listing description...")
    provider = get_provider()
    description = provider.write_description(state.confirmed, state.vision_result)

    state.description = description
    state.status = Status.DESCRIPTION_DONE
    save_session(state)

    print(f"  [agent 4] Description generated ({len(description)} chars)")
