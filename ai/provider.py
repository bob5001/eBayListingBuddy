"""
ai/provider.py — Model-agnostic AI interface.

Select backend via AI_PROVIDER env var:
  anthropic (default) — Anthropic SDK
  ollama              — local Ollama REST API
  openai              — OpenAI SDK (stub, extend as needed)

Interface:
  quick_description(image_paths)              -> str          Gate A preview
  identify_part(image_paths, hint)            -> VisionResult Agent 3
  write_description(confirmed, vision_result) -> str          Agent 4
  eval_listing(session_data)                  -> EvalResult   Agent 4b
"""

from __future__ import annotations

import base64
import json
import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

from models import ConfirmedListing, EvalResult, VisionResult
from config.settings import get_config


# ── Helpers ───────────────────────────────────────────────────────────────────

_MEDIA_TYPES = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".png": "image/png",  ".gif":  "image/gif",
    ".webp": "image/webp",
}


def _encode_image(path: str) -> tuple[str, str]:
    p = Path(path)
    media_type = _MEDIA_TYPES.get(p.suffix.lower(), "image/jpeg")
    return base64.b64encode(p.read_bytes()).decode(), media_type


def _load_prompt(name: str) -> str:
    return (Path(__file__).parent / "prompts" / name).read_text()


def _parse_json_block(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        return json.loads(match.group())
    raise ValueError("No JSON block found in response")


def _cap_images(paths: list[str], limit: int = 5) -> list[str]:
    """Cap image list and skip files that can't be read."""
    valid = []
    for p in paths:
        if Path(p).exists() and len(valid) < limit:
            valid.append(p)
    return valid


# ── Abstract interface ────────────────────────────────────────────────────────

class AIProvider(ABC):
    @abstractmethod
    def quick_description(self, image_paths: list[str]) -> str:
        """One cheap call: 'Looks like a vintage BMW fuel tank.' Used at Gate A."""

    @abstractmethod
    def identify_part(self, image_paths: list[str], hint: Optional[str] = None) -> VisionResult:
        """Full vision analysis: condition, markings, fitment details."""

    @abstractmethod
    def write_description(self, confirmed: ConfirmedListing, vision_result: VisionResult) -> str:
        """Generate HTML listing description ≤4000 chars."""

    @abstractmethod
    def eval_listing(self, session_data: dict) -> EvalResult:
        """Holistic coherence check before eBay submission."""


# ── Anthropic backend ─────────────────────────────────────────────────────────

class AnthropicProvider(AIProvider):
    def __init__(self):
        import anthropic as _anthropic
        cfg = get_config()
        if not cfg.anthropic_api_key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY not set. Add it to .env and restart."
            )
        self._client = _anthropic.Anthropic(api_key=cfg.anthropic_api_key)
        self._cfg = cfg

    def _image_blocks(self, paths: list[str]) -> list[dict]:
        blocks = []
        for path in _cap_images(paths):
            try:
                data, media_type = _encode_image(path)
                blocks.append({
                    "type": "image",
                    "source": {"type": "base64", "media_type": media_type, "data": data},
                })
            except Exception:
                pass
        return blocks

    def quick_description(self, image_paths: list[str]) -> str:
        blocks = self._image_blocks(image_paths)
        if not blocks:
            return "Could not read images."
        blocks.append({
            "type": "text",
            "text": "In one sentence, describe what you see. Be specific about make/model if visible.",
        })
        msg = self._client.messages.create(
            model=self._cfg.vision_model,
            max_tokens=80,
            messages=[{"role": "user", "content": blocks}],
        )
        return msg.content[0].text.strip()

    def identify_part(self, image_paths: list[str], hint: Optional[str] = None) -> VisionResult:
        prompt = _load_prompt("identify_part.txt")
        if hint:
            prompt += f"\n\nSearch hint: {hint}"
        blocks = self._image_blocks(image_paths)
        blocks.append({"type": "text", "text": prompt})
        msg = self._client.messages.create(
            model=self._cfg.vision_model,
            max_tokens=1000,
            messages=[{"role": "user", "content": blocks}],
        )
        raw = msg.content[0].text
        try:
            return VisionResult(**_parse_json_block(raw))
        except Exception:
            return VisionResult(part_type="Unknown", raw_notes=raw)

    def write_description(self, confirmed: ConfirmedListing, vision_result: VisionResult) -> str:
        prompt = _load_prompt("write_listing.txt").format(
            title=confirmed.title,
            part_type=confirmed.part_type,
            make=confirmed.make,
            model_name=confirmed.model_name,
            year_range=confirmed.year_range,
            condition=confirmed.condition.value,
            condition_description=confirmed.condition_description,
            condition_notes="\n".join(vision_result.condition.get("notes", [])),
            identifiers=json.dumps(vision_result.identifiers, indent=2),
            price=confirmed.price,
            additional_fitment=confirmed.additional_fitment,
            seller_notes=confirmed.seller_notes,
        )
        msg = self._client.messages.create(
            model=self._cfg.description_model,
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )
        return msg.content[0].text.strip()

    def eval_listing(self, session_data: dict) -> EvalResult:
        confirmed = session_data.get("confirmed") or {}
        condition = (confirmed.get("condition") or "unknown") if isinstance(confirmed, dict) else "unknown"
        prompt = f"""You are reviewing an eBay listing before it goes live. Evaluate coherence.

Session (JSON):
{json.dumps(session_data, indent=2, default=str)}

Check:
1. Does the description match the confirmed part identity and condition?
2. Does the eBay condition label ({condition}) match the language in the description?
3. Are there inconsistencies between vision notes and the description?
4. Does the price seem plausible for this part and condition?

Respond ONLY with valid JSON — no markdown, no explanation:
{{
  "passed": true,
  "issues": [],
  "warnings": [],
  "summary": "one sentence"
}}"""
        msg = self._client.messages.create(
            model=self._cfg.description_model,
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = msg.content[0].text
        try:
            return EvalResult(**_parse_json_block(raw))
        except Exception:
            return EvalResult(
                passed=True,
                warnings=["Eval response could not be parsed — review manually."],
                summary=raw[:200],
            )


# ── Ollama backend ────────────────────────────────────────────────────────────

class OllamaProvider(AIProvider):
    def __init__(self):
        import requests as _req
        cfg = get_config()
        self._base = cfg.ollama_base_url.rstrip("/")
        self._vision_model = cfg.vision_model
        self._desc_model = cfg.description_model
        self._req = _req

    def _generate(self, model: str, prompt: str, image_paths: list[str] = None) -> str:
        payload: dict = {"model": model, "prompt": prompt, "stream": False}
        if image_paths:
            encoded = []
            for p in _cap_images(image_paths):
                try:
                    data, _ = _encode_image(p)
                    encoded.append(data)
                except Exception:
                    pass
            if encoded:
                payload["images"] = encoded
        resp = self._req.post(f"{self._base}/api/generate", json=payload, timeout=180)
        resp.raise_for_status()
        return resp.json().get("response", "")

    def quick_description(self, image_paths: list[str]) -> str:
        return self._generate(
            self._vision_model,
            "In one sentence, describe what you see. Be specific about make/model if visible.",
            image_paths,
        ).strip()

    def identify_part(self, image_paths: list[str], hint: Optional[str] = None) -> VisionResult:
        prompt = _load_prompt("identify_part.txt")
        if hint:
            prompt += f"\n\nSearch hint: {hint}"
        raw = self._generate(self._vision_model, prompt, image_paths)
        try:
            return VisionResult(**_parse_json_block(raw))
        except Exception:
            return VisionResult(part_type="Unknown", raw_notes=raw)

    def write_description(self, confirmed: ConfirmedListing, vision_result: VisionResult) -> str:
        prompt = _load_prompt("write_listing.txt").format(
            title=confirmed.title,
            part_type=confirmed.part_type,
            make=confirmed.make,
            model_name=confirmed.model_name,
            year_range=confirmed.year_range,
            condition=confirmed.condition.value,
            condition_description=confirmed.condition_description,
            condition_notes="\n".join(vision_result.condition.get("notes", [])),
            identifiers=json.dumps(vision_result.identifiers),
            price=confirmed.price,
            additional_fitment=confirmed.additional_fitment,
            seller_notes=confirmed.seller_notes,
        )
        return self._generate(self._desc_model, prompt).strip()

    def eval_listing(self, session_data: dict) -> EvalResult:
        confirmed = session_data.get("confirmed") or {}
        condition = (confirmed.get("condition") or "unknown") if isinstance(confirmed, dict) else "unknown"
        prompt = f"""Evaluate this eBay listing for coherence before it goes live.

{json.dumps(session_data, indent=2, default=str)}

Check: description matches part/condition ({condition}), price is reasonable, no inconsistencies.
Respond ONLY with JSON: {{"passed": true/false, "issues": [], "warnings": [], "summary": "..."}}"""
        raw = self._generate(self._desc_model, prompt)
        try:
            return EvalResult(**_parse_json_block(raw))
        except Exception:
            return EvalResult(passed=True, warnings=["Eval parse failed — review manually."], summary=raw[:200])


# ── Factory ───────────────────────────────────────────────────────────────────

def get_provider() -> AIProvider:
    cfg = get_config()
    if cfg.ai_provider == "ollama":
        return OllamaProvider()
    # "anthropic" is default; "openai" can be added as another backend here
    return AnthropicProvider()
