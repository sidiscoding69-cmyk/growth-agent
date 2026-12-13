"""Selective Gemini 3.1 Flash-Lite quality pass via OpenRouter.

All calls MUST be pre-reserved through ModelBudgetManager. No automatic retries
that would double-charge. Never used as a silent fallback for Ollama failures.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.config.schema import CloudQualityConfig, EnvSettings
from app.services.cost_control import BudgetExhausted, CostEstimate, ModelBudgetManager


class CloudQualityDisabled(Exception):
    """Cloud quality pass is off or no API key is configured."""


class CloudQualityError(Exception):
    """Provider call failed after reservation."""


@dataclass
class CloudQualityResult:
    eligible_for_human_review: bool
    reason: str
    draft: str
    optional_alternative: str | None
    confidence: float
    risk_flags: list[str]
    prompt_tokens: int | None
    completion_tokens: int | None
    actual_cost_usd: float
    latency_ms: int
    model: str
    skipped: bool = False
    skip_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "eligible_for_human_review": self.eligible_for_human_review,
            "reason": self.reason,
            "draft": self.draft,
            "optional_alternative": self.optional_alternative,
            "confidence": self.confidence,
            "risk_flags": self.risk_flags,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "actual_cost_usd": self.actual_cost_usd,
            "latency_ms": self.latency_ms,
            "model": self.model,
            "skipped": self.skipped,
            "skip_reason": self.skip_reason,
        }


def _parse_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence:
        cleaned = fence.group(1).strip()
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("Cloud response was not a JSON object")
    return data


class CloudQualityClient:
    OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

    def __init__(
        self,
        config: CloudQualityConfig,
        settings: EnvSettings,
        budget: ModelBudgetManager,
        *,
        timeout_seconds: float = 60.0,
    ) -> None:
        self.config = config
        self.settings = settings
        self.budget = budget
        self.timeout_seconds = timeout_seconds

    @property
    def enabled(self) -> bool:
        return bool(
            self.config.enabled_when_configured
            and self.settings.has_openrouter()
            and not self.config.use_search_grounding
            and not self.config.use_tools
        )

    def review(
        self,
        *,
        system: str,
        user: str,
        purpose: str = "cloud_quality_review",
    ) -> CloudQualityResult:
        if not self.enabled:
            raise CloudQualityDisabled("Cloud quality pass disabled or OPENROUTER_API_KEY missing")

        if self.config.use_search_grounding or self.config.use_tools:
            raise CloudQualityError("Search grounding and tools are disabled in v1")

        estimate: CostEstimate = self.budget.estimate_for_quality_item()
        try:
            reservation = self.budget.reserve(estimate, purpose=purpose)
        except BudgetExhausted:
            raise

        headers = {
            "Authorization": f"Bearer {self.settings.openrouter_api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://oldo.social",
            "X-Title": "Oldo Growth Agent",
        }
        # Cap generation; disable provider extras that can bill separately.
        payload: dict[str, Any] = {
            "model": self.config.model,
            "temperature": 0.2,
            "max_tokens": self.config.max_output_tokens_per_item,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "provider": {"require_parameters": True},
        }

        started = time.perf_counter()
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(self.OPENROUTER_URL, headers=headers, json=payload)
        except Exception as exc:  # noqa: BLE001
            self.budget.release(reservation.id)
            raise CloudQualityError(f"OpenRouter request failed: {exc}") from exc

        latency_ms = int((time.perf_counter() - started) * 1000)

        if resp.status_code >= 400:
            self.budget.release(reservation.id)
            # Redact any accidental key echo
            body = resp.text.replace(self.settings.openrouter_api_key or "", "***")
            raise CloudQualityError(f"OpenRouter HTTP {resp.status_code}: {body[:400]}")

        data = resp.json()
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            self.budget.release(reservation.id)
            raise CloudQualityError(f"Unexpected OpenRouter response shape") from exc

        usage = data.get("usage") or {}
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")

        # Prefer provider-reported cost when present; else recompute from tokens.
        actual_cost = None
        if isinstance(data.get("usage"), dict) and "cost" in data["usage"]:
            try:
                actual_cost = float(data["usage"]["cost"])
            except (TypeError, ValueError):
                actual_cost = None
        if actual_cost is None:
            in_tok = int(prompt_tokens or estimate.input_tokens)
            out_tok = int(completion_tokens or estimate.output_tokens)
            actual_cost = (
                (in_tok / 1_000_000) * self.config.input_usd_per_million
                + (out_tok / 1_000_000) * self.config.output_usd_per_million
            )

        try:
            parsed = _parse_json_object(text or "{}")
        except (json.JSONDecodeError, ValueError) as exc:
            # Commit estimated cost anyway — the call was made — then surface failure.
            self.budget.commit(
                reservation.id,
                actual_usd=float(actual_cost),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                provider="openrouter",
                model=self.config.model,
                purpose=purpose,
                latency_ms=latency_ms,
                status="invalid_json",
            )
            raise CloudQualityError(f"Invalid JSON from cloud model: {exc}") from exc

        self.budget.commit(
            reservation.id,
            actual_usd=float(actual_cost),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            provider="openrouter",
            model=self.config.model,
            purpose=purpose,
            latency_ms=latency_ms,
            status="ok",
        )

        return CloudQualityResult(
            eligible_for_human_review=bool(parsed.get("eligible_for_human_review", True)),
            reason=str(parsed.get("reason") or ""),
            draft=str(parsed.get("draft") or ""),
            optional_alternative=parsed.get("optional_alternative"),
            confidence=float(parsed.get("confidence") or 0.0),
            risk_flags=list(parsed.get("risk_flags") or []),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            actual_cost_usd=float(actual_cost),
            latency_ms=latency_ms,
            model=self.config.model,
        )
