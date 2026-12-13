"""Deterministic score arithmetic + optional local-model classification."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from app.ai.ollama_client import LocalCompletion, LocalLLMClient, LocalModelUnavailable
from app.ai.prompts.renderer import load_default_prompt
from app.ai.prompts.security import SAFETY_SYSTEM_CONSTRAINTS, build_secure_user_prompt

WEIGHTS = {
    "audience_fit": 0.30,
    "conversation_potential": 0.25,
    "contextual_relevance": 0.20,
    "engagement_quality": 0.15,
    "promotion_suitability": 0.10,
}


@dataclass
class ScoreResult:
    audience_fit: float
    conversation_potential: float
    contextual_relevance: float
    engagement_quality: float
    promotion_suitability: float
    overall: float
    reason: str
    recommended_action: str
    needs_nuanced_review: bool
    relevant: bool
    source: str  # heuristic|local_model
    model_meta: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "audience_fit": self.audience_fit,
            "conversation_potential": self.conversation_potential,
            "contextual_relevance": self.contextual_relevance,
            "engagement_quality": self.engagement_quality,
            "promotion_suitability": self.promotion_suitability,
            "overall": self.overall,
            "reason": self.reason,
            "recommended_action": self.recommended_action,
            "needs_nuanced_review": self.needs_nuanced_review,
            "relevant": self.relevant,
            "source": self.source,
        }


def weighted_overall(
    *,
    audience_fit: float,
    conversation_potential: float,
    contextual_relevance: float,
    engagement_quality: float,
    promotion_suitability: float,
    promotion_allowed: str,
) -> float:
    raw = (
        audience_fit * WEIGHTS["audience_fit"]
        + conversation_potential * WEIGHTS["conversation_potential"]
        + contextual_relevance * WEIGHTS["contextual_relevance"]
        + engagement_quality * WEIGHTS["engagement_quality"]
        + promotion_suitability * WEIGHTS["promotion_suitability"]
    )
    if promotion_allowed == "prohibited":
        raw = min(raw, 40.0)
    return round(max(0.0, min(100.0, raw)), 2)


def heuristic_score(item: dict[str, Any], *, keywords: list[str]) -> ScoreResult:
    """Offline-safe scorer used for dry-run and when Ollama is unavailable."""
    title = (item.get("title") or "").lower()
    excerpt = (item.get("content_excerpt") or "").lower()
    blob = f"{title}\n{excerpt}"
    hits = sum(1 for kw in keywords if kw.lower() in blob)
    base = 45.0 + min(40.0, hits * 12.0)
    meta = item.get("source_metadata") or {}
    comments = int(meta.get("comment_count") or meta.get("comments") or 0)
    engagement = min(90.0, 40.0 + comments * 2.0)
    promotion_allowed = str(item.get("promotion_allowed") or "unknown")
    promo = {"allowed": 80.0, "unknown": 45.0, "prohibited": 5.0}.get(promotion_allowed, 45.0)
    audience = min(95.0, base)
    conversation = min(95.0, 50.0 + min(40.0, comments))
    contextual = min(95.0, 55.0 + hits * 8.0)
    overall = weighted_overall(
        audience_fit=audience,
        conversation_potential=conversation,
        contextual_relevance=contextual,
        engagement_quality=engagement,
        promotion_suitability=promo,
        promotion_allowed=promotion_allowed,
    )
    relevant = overall >= 50 and hits > 0
    return ScoreResult(
        audience_fit=audience,
        conversation_potential=conversation,
        contextual_relevance=contextual,
        engagement_quality=engagement,
        promotion_suitability=promo,
        overall=overall,
        reason=f"Heuristic: {hits} keyword hit(s), ~{comments} comments",
        recommended_action="comment" if relevant else "monitor",
        needs_nuanced_review=overall >= 70 and promotion_allowed == "unknown",
        relevant=relevant,
        source="heuristic",
    )


def score_with_local_model(
    client: LocalLLMClient,
    item: dict[str, Any],
    *,
    campaign_name: str,
    keywords: list[str],
) -> ScoreResult:
    system = SAFETY_SYSTEM_CONSTRAINTS + "\n\n" + load_default_prompt("classification")
    user = build_secure_user_prompt(
        task=(
            f"Campaign: {campaign_name}\nKeywords: {', '.join(keywords)}\n"
            "Score this opportunity."
        ),
        source_blocks={
            "SOURCE_CONTENT": f"Title: {item.get('title')}\n\n{item.get('content_excerpt')}",
            "COMMUNITY": item.get("community_name"),
            "PROMOTION_POLICY": item.get("promotion_allowed"),
        },
    )
    try:
        completion: LocalCompletion = client.complete(
            system=system, user=user, purpose="local_classification"
        )
        data = completion.parse_json()
    except (LocalModelUnavailable, ValueError, json.JSONDecodeError):
        raise

    promotion_allowed = str(item.get("promotion_allowed") or "unknown")
    scores = {
        "audience_fit": float(data.get("audience_fit") or 0),
        "conversation_potential": float(data.get("conversation_potential") or 0),
        "contextual_relevance": float(data.get("contextual_relevance") or 0),
        "engagement_quality": float(data.get("engagement_quality") or 0),
        "promotion_suitability": float(data.get("promotion_suitability") or 0),
    }
    overall = weighted_overall(promotion_allowed=promotion_allowed, **scores)
    return ScoreResult(
        **scores,
        overall=overall,
        reason=str(data.get("reason") or "local model"),
        recommended_action=str(data.get("recommended_action") or "monitor"),
        needs_nuanced_review=bool(data.get("needs_nuanced_review")),
        relevant=bool(data.get("relevant", overall >= 55)),
        source="local_model",
        model_meta={
            "model": completion.model,
            "latency_ms": completion.latency_ms,
            "prompt_tokens": completion.prompt_tokens,
            "completion_tokens": completion.completion_tokens,
        },
    )
