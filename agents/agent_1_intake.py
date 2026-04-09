"""
Agent 1: Intake

Accepts a list of image paths, generates a SKU, creates the session
directory, copies images in, and writes the initial session.json.

Called by run_pipeline.py after the web intake form creates the session,
or directly for CLI-driven workflows.

Input:  image_paths (list), item_name_hint (str), notes (str)
Output: session.json with status="created"
"""

from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from config.settings import Status, get_config
from models import SessionState


def _make_sku(item_name: str) -> str:
    ts = datetime.now().strftime("%Y%m%d%H%M")
    if item_name.strip():
        slug = item_name.strip().lower()
        slug = "".join(c if c.isalnum() else "-" for c in slug)
        slug = "-".join(p for p in slug.split("-") if p)[:40]
        return f"{slug}-{ts}"
    return f"item-{ts}-{uuid.uuid4().hex[:6]}"


def main(
    image_paths: list[str],
    item_name_hint: str = "",
    notes: str = "",
    sku: str | None = None,
) -> SessionState:
    """
    Create a new session from raw image paths.
    Returns the SessionState written to disk.
    """
    cfg = get_config()

    if not image_paths:
        raise ValueError("At least one image path is required.")

    session_sku = sku or _make_sku(item_name_hint)
    session_dir = cfg.sessions_dir / session_sku
    images_dir = session_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    saved = []
    for src in image_paths:
        p = Path(src)
        if not p.exists():
            print(f"  [warn] Image not found, skipping: {src}")
            continue
        dest = images_dir / p.name
        shutil.copy2(p, dest)
        saved.append(p.name)

    if not saved:
        raise ValueError("No valid images could be copied.")

    state = SessionState(
        sku=session_sku,
        status=Status.CREATED,
        item_name_hint=item_name_hint.strip(),
        notes=notes.strip(),
        images=saved,
        created_at=datetime.now().isoformat(),
    )

    _write_session(session_dir, state)
    print(f"  [agent 1] Session created: {session_sku} ({len(saved)} image(s))")
    return state


# ── Session helpers (shared across agents) ────────────────────────────────────

def load_session(sku: str) -> SessionState:
    cfg = get_config()
    path = cfg.sessions_dir / sku / "session.json"
    if not path.exists():
        raise FileNotFoundError(f"Session not found: {sku}")
    return SessionState(**json.loads(path.read_text()))


def save_session(state: SessionState) -> None:
    cfg = get_config()
    session_dir = cfg.sessions_dir / state.sku
    _write_session(session_dir, state)


def _write_session(session_dir: Path, state: SessionState) -> None:
    path = session_dir / "session.json"
    path.write_text(state.model_dump_json(indent=2))


def image_paths_for_session(state: SessionState) -> list[str]:
    cfg = get_config()
    images_dir = cfg.sessions_dir / state.sku / "images"
    return [str(images_dir / img) for img in state.images]
