"""
run_pipeline.py — Orchestrator and gate runner for eBayListingBuddy.

Commands:
  auth                  Run eBay OAuth flow
  setup                 Validate credentials and show business policies
  create                Full pipeline from existing session (SKU required)
  resume                Resume an interrupted session
  list                  Show active eBay listings
  sessions              Show local sessions and their status
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from agents.agent_1_intake import load_session, save_session
from config.settings import Status, get_config
from models import ConditionEnum, ConfirmedListing
from validators import (
    ValidationError,
    validate_confirmed_listing,
    validate_description,
    validate_images_present,
    validate_submission_ready,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _image_paths(state) -> list[str]:
    from agents.agent_1_intake import image_paths_for_session
    return image_paths_for_session(state)


def _print_header(text: str) -> None:
    click.echo(f"\n{'─' * 56}")
    click.echo(f"  {text}")
    click.echo(f"{'─' * 56}")


def _warn(msg: str) -> None:
    click.echo(click.style(f"  ⚠  {msg}", fg="yellow"))


def _error(msg: str) -> None:
    click.echo(click.style(f"  ✗  {msg}", fg="red"))


def _ok(msg: str) -> None:
    click.echo(click.style(f"  ✓  {msg}", fg="green"))


# ── Gate functions ────────────────────────────────────────────────────────────

def gate_a(state) -> str:
    """Gate A: identification method. Returns 'visual' or 'text'."""
    _print_header("GATE A — Identification")

    images = _image_paths(state)
    try:
        validate_images_present(images)
    except ValidationError as e:
        _error(str(e))
        sys.exit(1)

    # Quick model description (cheap call)
    if get_config().has_ai_credentials():
        from ai.provider import get_provider
        click.echo("\n  Analysing images...")
        try:
            desc = get_provider().quick_description(images)
            click.echo(f"\n  Looks like: {desc}")
        except Exception as e:
            click.echo(f"\n  (Image preview unavailable: {e})")
    else:
        click.echo("\n  (AI credentials not set — skipping preview)")

    if state.item_name_hint:
        click.echo(f"\n  Item name hint: {state.item_name_hint}")

    click.echo()
    choice = click.prompt(
        "  Search method",
        type=click.Choice(["v", "t"], case_sensitive=False),
        default="v",
        show_choices=False,
        prompt_suffix=" ([v]isual search / [t]ext search): ",
    )
    return "visual" if choice.lower() == "v" else "text"


def gate_b(state) -> str:
    """Gate B: confirm search results. Returns confirmed part name."""
    _print_header("GATE B — Search Results")

    results = state.search_results
    if results and results.name:
        click.echo(f"\n  Found:  {results.name}")
        if results.raw_results:
            click.echo("  Also:   " + " / ".join(results.raw_results[:3]))
    else:
        click.echo("\n  No results from search.")

    confirmed_name = click.prompt(
        "\n  Part name",
        default=results.name if (results and results.name) else state.item_name_hint or "",
        prompt_suffix=" (edit or press Enter to accept): ",
    )

    extra = click.prompt(
        "  Additional context",
        default="",
        prompt_suffix=" (optional notes, press Enter to skip): ",
    )
    if extra:
        state.notes = f"{state.notes}\n{extra}".strip()

    return confirmed_name.strip()


def gate_c(state) -> ConfirmedListing:
    """Gate C: full human confirmation of identity, condition, price."""
    _print_header("GATE C — Confirm Listing Data")

    vr = state.vision_result
    sr = state.search_results

    # Defaults from vision result
    default_part = (vr.part_type if vr else None) or (sr.name if sr else state.item_name_hint)
    default_make = (vr.probable_fitment.get("make") if vr else None) or ""
    default_model = (vr.probable_fitment.get("model") if vr else None) or ""
    default_year = (vr.probable_fitment.get("year_range") if vr else None) or ""
    default_condition = (vr.condition.get("overall") if vr else None) or "USED_GOOD"

    if vr:
        click.echo("\n  Vision assessment:")
        click.echo(f"    Part:      {vr.part_type}")
        click.echo(f"    Fitment:   {default_make} {default_model} ({default_year})")
        click.echo(f"    Condition: {default_condition}")
        if vr.condition.get("notes"):
            for note in vr.condition["notes"]:
                click.echo(f"              • {note}")
        if vr.identifiers:
            for k, v in vr.identifiers.items():
                if v:
                    click.echo(f"    {k}: {v}")

    click.echo()
    while True:
        data = {
            "part_type":   click.prompt("  Part type",   default=default_part),
            "make":        click.prompt("  Make",        default=default_make),
            "model_name":  click.prompt("  Model",       default=default_model),
            "year_range":  click.prompt("  Year range",  default=default_year),
            "condition":   click.prompt(
                "  Condition",
                default=default_condition,
                prompt_suffix=f" ({'/'.join(e.value for e in ConditionEnum)}): ",
            ),
            "condition_description": click.prompt(
                "  Condition description",
                default=", ".join(vr.condition.get("notes", [])[:2]) if vr else "",
                prompt_suffix=" (brief): ",
            ),
            "price": float(click.prompt("  Price (USD)", default="0.00")),
            "additional_fitment": click.prompt(
                "  Additional fitment notes",
                default="",
                prompt_suffix=" (optional): ",
            ),
            "seller_notes": click.prompt(
                "  Seller notes",
                default=state.notes or "",
                prompt_suffix=" (optional): ",
            ),
        }

        # Auto-build title
        title_default = f"{data['make']} {data['model_name']} {data['part_type']} {data['year_range']}".strip()
        data["title"] = click.prompt("  eBay title", default=title_default[:80])

        try:
            warnings = validate_confirmed_listing(data)
            for w in warnings:
                _warn(w)
            confirmed = ConfirmedListing(**data)
            break
        except (ValidationError, Exception) as e:
            _error(str(e))
            if not click.confirm("  Try again?", default=True):
                sys.exit(1)

    return confirmed


def gate_d(state) -> str:
    """Gate D: review and optionally edit the generated description."""
    _print_header("GATE D — Description Review")

    description = state.description
    click.echo(f"\n  Length: {len(description)} chars\n")
    click.echo("  " + "─" * 52)
    # Show first 1200 chars to avoid flooding the terminal
    preview = description[:1200]
    if len(description) > 1200:
        preview += f"\n  ... ({len(description) - 1200} more chars)"
    click.echo(preview)
    click.echo("  " + "─" * 52)

    try:
        warnings = validate_description(
            description,
            state.confirmed.condition.value if state.confirmed else "",
        )
        for w in warnings:
            _warn(w)
    except ValidationError as e:
        _error(str(e))
        if not click.confirm("  Description has an error. Continue anyway?", default=False):
            sys.exit(1)

    choice = click.prompt(
        "\n  Use this description?",
        type=click.Choice(["y", "n", "e"], case_sensitive=False),
        default="y",
        prompt_suffix=" ([y]es / [n]o abort / [e]dit): ",
    )

    if choice == "n":
        click.echo("  Aborting.")
        sys.exit(0)

    if choice == "e":
        edited = click.edit(description)
        if edited and edited.strip():
            description = edited.strip()
            click.echo(f"  Using edited description ({len(description)} chars).")

    return description


def gate_e(state) -> bool:
    """Gate E: final publish confirmation. Returns True to publish."""
    _print_header("GATE E — Publish Confirmation")

    try:
        warnings = validate_submission_ready(state.model_dump())
        for w in warnings:
            _warn(w)
    except ValidationError as e:
        _error(str(e))
        return False

    # Show eval result if present
    if state.eval_result:
        er = state.eval_result
        status = "PASSED" if er.passed else "FLAGGED"
        click.echo(f"\n  Eval: {status} — {er.summary}")
        for issue in er.issues:
            _error(f"Issue: {issue}")
        for w in er.warnings:
            _warn(f"Warning: {w}")

    confirmed = state.confirmed
    click.echo(f"\n  Title:     {confirmed.title}")
    click.echo(f"  Condition: {confirmed.condition.value}")
    click.echo(f"  Price:     ${confirmed.price:.2f}")
    click.echo(f"  Fitment:   {confirmed.make} {confirmed.model_name} ({confirmed.year_range})")
    click.echo(f"  Env:       {get_config().ebay_environment.upper()}")

    return click.confirm("\n  Publish this listing?", default=False)


# ── CLI commands ──────────────────────────────────────────────────────────────

@click.group()
def cli():
    """eBayListingBuddy — vintage motorcycle part listing pipeline."""


@cli.command()
def auth():
    """Run the eBay OAuth authorization flow."""
    from auth.oauth import run_auth_flow
    run_auth_flow()


@cli.command()
def setup():
    """Validate credentials and display business policies."""
    cfg = get_config()
    click.echo(f"\nEnvironment: {cfg.ebay_environment}")
    if not cfg.has_ebay_credentials():
        _error("eBay credentials not configured. Fill in .env.")
        return
    _ok("eBay credentials present.")
    if not cfg.has_ai_credentials():
        _warn("AI credentials not configured. Fill in ANTHROPIC_API_KEY in .env.")
    else:
        _ok(f"AI provider: {cfg.ai_provider} ({cfg.vision_model})")

    from api.account import show_policies
    try:
        show_policies()
    except Exception as e:
        _error(f"Could not fetch policies: {e}")


@cli.command()
@click.argument("sku")
def create(sku: str):
    """Run the full listing pipeline for an existing session SKU."""
    from agents import agent_2a_visual_search, agent_2b_text_search
    from agents import agent_3_vision, agent_4_description, agent_4b_eval, agent_5_ebay

    try:
        state = load_session(sku)
    except FileNotFoundError:
        _error(f"Session not found: {sku}")
        sys.exit(1)

    click.echo(f"\n  Session: {sku} (status: {state.status})")

    # Gate A — identification method
    search_type = gate_a(state)
    state.status = Status.SEARCH_PENDING
    save_session(state)

    # Run search agent
    if search_type == "visual":
        agent_2a_visual_search.main(sku)
    else:
        query = state.item_name_hint
        if not query:
            query = click.prompt("  Enter part name to search for")
        agent_2b_text_search.main(sku, query=query)
    state = load_session(sku)

    # Gate B — confirm search results
    confirmed_name = gate_b(state)
    if state.search_results:
        state.search_results.name = confirmed_name
    save_session(state)

    # Agent 3 — vision analysis
    agent_3_vision.main(sku)
    state = load_session(sku)

    # Gate C — full human confirmation
    confirmed = gate_c(state)
    state.confirmed = confirmed
    state.status = Status.VISION_DONE
    save_session(state)

    # Agent 4 — description
    state.status = Status.DESCRIPTION_PENDING
    save_session(state)
    agent_4_description.main(sku)
    state = load_session(sku)

    # Gate D — description review
    final_description = gate_d(state)
    state.description = final_description
    state.status = Status.DESCRIPTION_DONE
    save_session(state)

    # Agent 4b — eval
    state.status = Status.EVAL_PENDING
    save_session(state)
    try:
        agent_4b_eval.main(sku)
    except Exception as e:
        _warn(f"Eval agent failed ({e}) — continuing without eval.")
    state = load_session(sku)

    # Gate E — publish confirmation
    if not gate_e(state):
        click.echo("  Not published. Session saved — resume any time.")
        sys.exit(0)

    # Agent 5 — eBay submission
    state.status = Status.SUBMISSION_PENDING
    save_session(state)
    agent_5_ebay.main(sku)
    state = load_session(sku)

    if state.listing_id:
        _ok(f"Listing live! eBay item number: {state.listing_id}")
    else:
        _warn("Submission may not have completed. Check session.json.")


@cli.command()
@click.argument("sku")
def resume(sku: str):
    """Resume a pipeline from its current status."""
    click.echo(f"Resuming session {sku}...")
    # Delegate to create — it reads status and skips completed steps
    # (Future: make each agent idempotent on already-completed status)
    from click.testing import CliRunner
    ctx = click.get_current_context()
    ctx.invoke(create, sku=sku)


@cli.command("list")
def list_listings():
    """Show active eBay listings."""
    cfg = get_config()
    if not cfg.has_ebay_credentials():
        _error("eBay credentials not configured.")
        return
    from api.offer import get_active_listings
    try:
        resp = get_active_listings()
        offers = resp.get("offers", [])
        if not offers:
            click.echo("No active listings.")
            return
        click.echo(f"\n{'SKU':<30} {'listingId':<16} {'Price':>8}  Title")
        click.echo("─" * 80)
        for o in offers:
            sku = o.get("sku", "")
            lid = o.get("listing", {}).get("listingId", "")
            price = o.get("pricingSummary", {}).get("price", {}).get("value", "")
            title = o.get("listing", {}).get("title", "")[:30]
            click.echo(f"{sku:<30} {lid:<16} {price:>8}  {title}")
    except Exception as e:
        _error(f"Could not fetch listings: {e}")


@cli.command()
def sessions():
    """Show local sessions and their current status."""
    cfg = get_config()
    sessions_dir = cfg.sessions_dir
    if not sessions_dir.exists():
        click.echo("No sessions directory found.")
        return

    rows = []
    for session_json in sorted(sessions_dir.glob("*/session.json")):
        try:
            data = json.loads(session_json.read_text())
            rows.append((data.get("sku", "?"), data.get("status", "?"), data.get("created_at", "")[:16]))
        except Exception:
            pass

    if not rows:
        click.echo("No sessions found.")
        return

    click.echo(f"\n{'SKU':<45} {'Status':<20} Created")
    click.echo("─" * 80)
    for sku, status, created in rows:
        click.echo(f"{sku:<45} {status:<20} {created}")


if __name__ == "__main__":
    cli()
