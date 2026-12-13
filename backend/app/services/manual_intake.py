"""Manual URL intake — especially Reddit while live collection is gated."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.ai.drafting import generate_draft
from app.ai.scoring import heuristic_score
from app.config.schema import AppConfig
from app.db.models import Draft, Opportunity, utcnow
from app.paths import data_dir, raw_artifacts_dir
from app.publishing.url_validator import UrlValidationError, validate_publish_url
from app.services.campaign_match import match_campaign
from app.services.deduplication import DeduplicationService
from app.services.normalization import map_raw_to_opportunity_fields
from app.services.prompt_studio import resolve_live_drafting_context

PLATFORM_HOST_HINTS = {
    "reddit": ("reddit.com", "old.reddit.com"),
    "youtube": ("youtube.com", "youtu.be"),
    "instagram": ("instagram.com",),
    "hacker_news": ("news.ycombinator.com",),
    "product_hunt": ("producthunt.com",),
}


@dataclass
class IntakeResult:
    status: str
    opportunity_id: str | None = None
    draft_id: str | None = None
    warnings: list[str] | None = None
    errors: list[str] | None = None
    item: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "opportunity_id": self.opportunity_id,
            "draft_id": self.draft_id,
            "warnings": self.warnings or [],
            "errors": self.errors or [],
            "item": self.item,
        }


def detect_platform(url: str, explicit: str | None = None) -> str:
    if explicit:
        return explicit.strip().lower()
    host = (urlparse(url).hostname or "").lower().removeprefix("www.")
    for platform, hosts in PLATFORM_HOST_HINTS.items():
        if any(host == h or host.endswith("." + h) for h in hosts):
            return platform
    raise ValueError(f"Could not detect platform from URL host: {host}")


def build_intake_raw(
    *,
    platform: str,
    url: str,
    title: str | None = None,
    excerpt: str | None = None,
    campaign_id: str | None = None,
    community_name: str | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    validated = validate_publish_url(url)
    detected = detect_platform(validated.canonical, platform)
    if detected != platform.strip().lower():
        # Allow explicit override only when host still matches an allowlisted platform
        pass
    promo = "unknown"
    if detected == "reddit" and community_name:
        from app.adapters.octosift import promotion_for_subreddit

        promo = promotion_for_subreddit(community_name)

    evidence = [{"url": validated.canonical, "excerpt": (excerpt or title or "")[:500]}]
    if notes:
        evidence.append({"url": validated.canonical, "excerpt": f"operator_notes: {notes[:500]}"})

    return {
        "platform": detected,
        "source_adapter": "manual",
        "source_external_id": None,
        "source_url": validated.canonical,
        "author_display_name": None,
        "community_name": community_name,
        "title": title,
        "content_excerpt": excerpt,
        "campaign_id": campaign_id,
        "evidence": evidence,
        "source_metadata": {
            "manual_intake": True,
            "operator_notes": notes,
            "original_url": validated.original,
        },
        "promotion_allowed": promo,
        "recommended_action": "comment" if promo != "prohibited" else "monitor",
    }


def queue_path() -> Path:
    path = data_dir() / "manual_intake_queue.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def enqueue_intake(raw: dict[str, Any]) -> Path:
    """Append to the batch pickup queue (also persisted as opportunity immediately by ingest)."""
    path = queue_path()
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(raw, ensure_ascii=False) + "\n")
    return path


def load_queued_intakes(*, clear: bool = False) -> list[dict[str, Any]]:
    path = queue_path()
    if not path.exists():
        return []
    items: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            items.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    if clear and items:
        path.write_text("", encoding="utf-8")
    return items


def ingest_manual_url(
    session: Session,
    config: AppConfig,
    *,
    platform: str,
    url: str,
    title: str | None = None,
    excerpt: str | None = None,
    campaign_id: str | None = None,
    community_name: str | None = None,
    notes: str | None = None,
    run_id: str | None = None,
    enqueue: bool = True,
) -> IntakeResult:
    if platform.lower() == "reddit" and not config.reddit.manual_url_intake_enabled:
        return IntakeResult(
            status="blocked",
            errors=["reddit.manual_url_intake_enabled is false"],
        )

    try:
        raw = build_intake_raw(
            platform=platform,
            url=url,
            title=title,
            excerpt=excerpt,
            campaign_id=campaign_id,
            community_name=community_name,
            notes=notes,
        )
    except (UrlValidationError, ValueError) as exc:
        return IntakeResult(status="error", errors=[str(exc)])

    if enqueue:
        enqueue_intake(raw)

    try:
        mapped = map_raw_to_opportunity_fields(raw)
    except ValueError as exc:
        return IntakeResult(status="error", errors=[str(exc)])

    deduper = DeduplicationService(session)
    kept, dupes = deduper.filter_raw_items([mapped])
    if dupes and not kept:
        return IntakeResult(
            status="duplicate",
            warnings=["URL already exists as an opportunity"],
            item=mapped,
        )

    item = kept[0]
    campaign = match_campaign(
        title=item.get("title"),
        excerpt=item.get("content_excerpt"),
        campaigns=config.campaigns,
        explicit_id=item.get("campaign_id") or campaign_id,
    )
    if campaign is not None:
        item["campaign_id"] = campaign.id
    keywords = list(campaign.keywords) if campaign else [
        kw for c in config.campaigns if c.enabled for kw in c.keywords
    ]
    campaign_name = campaign.name if campaign else "general"
    score = heuristic_score(item, keywords=keywords)
    allow_oldo = item.get("promotion_allowed") == "allowed"

    # Prefer local Qwen for real operator intake; fall back to heuristic if Ollama is down.
    local_client = None
    use_local = False
    try:
        from app.ai.ollama_client import LocalLLMClient

        local_client = LocalLLMClient(config.models.local)
        use_local, _avail_msg = local_client.is_available()
    except Exception:  # noqa: BLE001 — intake must never crash on model probe
        local_client = None
        use_local = False

    prompt_ctx = resolve_live_drafting_context(
        session,
        platform=str(item.get("platform") or platform),
        batch_name="manual",
    )
    draft = generate_draft(
        item,
        campaign_name=campaign_name,
        allow_oldo=allow_oldo,
        client=local_client,
        use_local=use_local,
        prompt_ctx=prompt_ctx,
    )

    opp_id = str(uuid.uuid4())
    opp = Opportunity(
        id=opp_id,
        platform=item["platform"],
        source_adapter="manual",
        source_external_id=item.get("source_external_id"),
        source_url=item["source_url"],
        canonical_source_key=item["canonical_source_key"],
        author_display_name=item.get("author_display_name"),
        community_name=item.get("community_name"),
        title=item.get("title"),
        content_excerpt=item.get("content_excerpt"),
        campaign_id=item.get("campaign_id"),
        evidence=item.get("evidence") or [],
        source_metadata={
            **(item.get("source_metadata") or {}),
            "score_source": score.source,
            "draft_source": draft.source,
        },
        relevance_score=score.contextual_relevance,
        conversation_score=score.conversation_potential,
        engagement_quality_score=score.engagement_quality,
        promotion_suitability_score=score.promotion_suitability,
        overall_score=score.overall,
        reason_selected=score.reason,
        recommended_action=item.get("recommended_action") or score.recommended_action,
        draft_text=draft.text,
        disclosure_required=draft.disclosure_included,
        promotion_allowed=item.get("promotion_allowed") or "unknown",
        review_status="drafted",
        run_id=run_id,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    session.add(opp)
    draft_id = str(uuid.uuid4())
    model_meta = draft.model_meta or {}
    session.add(
        Draft(
            id=draft_id,
            opportunity_id=opp_id,
            text=draft.text,
            version=1,
            model_provider="ollama" if draft.source == "local_model" else "heuristic",
            model_name=str(model_meta.get("model") or ("qwen" if draft.source == "local_model" else "manual_intake")),
            disclosure_ok=draft.disclosure_included,
            review_status="drafted",
        )
    )
    session.flush()

    artifact = raw_artifacts_dir() / f"manual_intake_{opp_id}.json"
    artifact.write_text(json.dumps({"raw": raw, "mapped": item}, indent=2), encoding="utf-8")

    warnings: list[str] = []
    if draft.source == "local_model":
        warnings.append(f"Draft generated by local model ({(draft.model_meta or {}).get('model', 'ollama')}).")
    else:
        warnings.append("Draft used heuristic template (local model unavailable).")
    if item.get("promotion_allowed") == "prohibited":
        warnings.append("Community marked promotion-prohibited; draft avoids Oldo mention.")
    if platform.lower() == "reddit" and not config.reddit.live_collection_enabled:
        warnings.append("Live Reddit collection still gated; this intake used operator-supplied context only.")

    return IntakeResult(
        status="ok",
        opportunity_id=opp_id,
        draft_id=draft_id,
        warnings=warnings,
        item={**(item or {}), "draft_source": draft.source, "draft_preview": draft.text[:240]},
    )
