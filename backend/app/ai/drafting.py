"""First-pass draft generation (local model or deterministic template)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from app.ai.ollama_client import LocalLLMClient, LocalModelUnavailable
from app.ai.prompts.renderer import load_default_prompt
from app.ai.prompts.security import SAFETY_SYSTEM_CONSTRAINTS, build_secure_user_prompt
from app.services.prompt_studio import LiveDraftingContext

DISCLOSURE = "I'm part of the Oldo team"


@dataclass
class DraftResult:
    text: str
    mentions_oldo: bool
    disclosure_included: bool
    confidence: float
    source: str
    model_meta: dict[str, Any] | None = None


def heuristic_draft(
    item: dict[str, Any],
    *,
    allow_oldo: bool,
    disclosure: str = DISCLOSURE,
) -> DraftResult:
    title = (item.get("title") or "this discussion").strip()
    community = item.get("community_name") or "the community"
    core = (
        f"Interesting point about “{title[:80]}”. "
        f"One angle that often gets underexplored in {community} is how people "
        f"actually find others who want to keep the conversation going beyond a single thread."
    )
    mentions = False
    disclosure_included = False
    if allow_oldo and item.get("promotion_allowed") == "allowed":
        core += (
            f" If anyone here likes topic-led conversations with strangers who share a mood, "
            f"oldo.social is worth a look — {disclosure}."
        )
        mentions = True
        disclosure_included = True
    return DraftResult(
        text=core,
        mentions_oldo=mentions,
        disclosure_included=disclosure_included,
        confidence=0.55,
        source="heuristic",
    )


def _compose_system_prompt(ctx: LiveDraftingContext | None) -> tuple[str, str]:
    """Build system prompt from Prompt Studio context; return (system, disclosure)."""
    if ctx is None:
        return SAFETY_SYSTEM_CONSTRAINTS + "\n\n" + load_default_prompt("drafting"), DISCLOSURE

    parts = [SAFETY_SYSTEM_CONSTRAINTS, ctx.drafting_body.strip()]
    if ctx.brand_body.strip():
        parts.append("BRAND FACTS\n" + ctx.brand_body.strip())
    structured_bits: list[str] = []
    if ctx.brand_structured:
        prohibited = ctx.brand_structured.get("prohibited_claims")
        if prohibited:
            structured_bits.append(f"Prohibited claims: {prohibited}")
        product_url = ctx.brand_structured.get("product_url")
        if product_url:
            structured_bits.append(f"Product URL: {product_url}")
    if structured_bits:
        parts.append("BRAND STRUCTURED\n" + "\n".join(structured_bits))

    brief_bits: list[str] = []
    if ctx.run_brief_nl.strip():
        brief_bits.append(ctx.run_brief_nl.strip())
    for key in ("tone", "draft_length", "oldo_mention", "language"):
        val = ctx.run_brief_structured.get(key)
        if val:
            brief_bits.append(f"{key}: {val}")
    if brief_bits:
        parts.append("RUN BRIEF\n" + "\n".join(brief_bits))

    return "\n\n".join(p for p in parts if p), ctx.disclosure or DISCLOSURE


def draft_with_local_model(
    client: LocalLLMClient,
    item: dict[str, Any],
    *,
    campaign_name: str,
    allow_oldo: bool,
    prompt_ctx: LiveDraftingContext | None = None,
) -> DraftResult:
    system, disclosure = _compose_system_prompt(prompt_ctx)
    user = build_secure_user_prompt(
        task=(
            f"Campaign: {campaign_name}\n"
            f"Platform: {item.get('platform')}\n"
            f"promotion_allowed: {item.get('promotion_allowed')}\n"
            f"allow_oldo_mention: {allow_oldo}\n"
            f"Approved disclosure line: {disclosure}\n"
            f"Prompt profile: {(prompt_ctx.profile_name if prompt_ctx else 'drafting')}"
        ),
        source_blocks={
            "SOURCE_CONTENT": f"Title: {item.get('title')}\n\n{item.get('content_excerpt')}",
            "COMMUNITY": item.get("community_name"),
        },
    )
    completion = client.complete(system=system, user=user, purpose="local_draft")
    data = completion.parse_json()
    text = str(data.get("draft") or "").strip()
    if not text or text in {"...", "…", ".", "draft"} or len(text) < 20:
        raise ValueError(f"Weak/empty draft from local model: {text!r}")
    return DraftResult(
        text=text,
        mentions_oldo=bool(data.get("mentions_oldo")),
        disclosure_included=bool(data.get("disclosure_included")),
        confidence=float(data.get("confidence") or 0.5),
        source="local_model",
        model_meta={
            "model": completion.model,
            "latency_ms": completion.latency_ms,
            "prompt_tokens": completion.prompt_tokens,
            "completion_tokens": completion.completion_tokens,
            "prompt_profile": prompt_ctx.profile_name if prompt_ctx else "drafting",
        },
    )


def generate_draft(
    item: dict[str, Any],
    *,
    campaign_name: str,
    allow_oldo: bool,
    client: LocalLLMClient | None,
    use_local: bool,
    prompt_ctx: LiveDraftingContext | None = None,
) -> DraftResult:
    disclosure = prompt_ctx.disclosure if prompt_ctx else DISCLOSURE
    if use_local and client is not None:
        try:
            return draft_with_local_model(
                client,
                item,
                campaign_name=campaign_name,
                allow_oldo=allow_oldo,
                prompt_ctx=prompt_ctx,
            )
        except (LocalModelUnavailable, ValueError, json.JSONDecodeError):
            # Caller decides whether to mark pending; heuristic keeps the batch moving.
            pass
    return heuristic_draft(item, allow_oldo=allow_oldo, disclosure=disclosure)
