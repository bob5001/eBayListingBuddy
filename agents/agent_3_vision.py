"""
Agent 3: Vision Analysis

Passes the session images + confirmed part name hint to the AI provider.
Extracts condition details, casting numbers, OEM markings, and probable fitment.

Input:  SessionState with status="search_done" (search_results confirmed at Gate B)
Output: SessionState with status="vision_done", vision_result populated
"""

from __future__ import annotations

from agents.agent_1_intake import load_session, save_session, image_paths_for_session
from ai.provider import get_provider
from config.settings import Status


def main(sku: str) -> None:
    state = load_session(sku)
    images = image_paths_for_session(state)

    if not images:
        print("  [agent 3] No images in session.")
        return

    hint = None
    if state.search_results and state.search_results.name:
        hint = state.search_results.name

    print(f"  [agent 3] Running vision analysis ({len(images)} image(s))...")
    provider = get_provider()
    vision_result = provider.identify_part(images, hint=hint)

    state.vision_result = vision_result
    state.status = Status.VISION_DONE
    save_session(state)

    print(f"  [agent 3] Part: {vision_result.part_type} (confidence: {vision_result.confidence:.0%})")
    if vision_result.condition.get("overall"):
        print(f"  [agent 3] Condition: {vision_result.condition['overall']}")
