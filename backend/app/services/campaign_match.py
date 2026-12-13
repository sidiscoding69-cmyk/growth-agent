"""Deterministic campaign assignment from keywords when adapters omit campaign_id."""

from __future__ import annotations

from app.config.schema import CampaignDef


def match_campaign(
    *,
    title: str | None,
    excerpt: str | None,
    campaigns: list[CampaignDef],
    explicit_id: str | None = None,
) -> CampaignDef | None:
    if explicit_id:
        for c in campaigns:
            if c.id == explicit_id and c.enabled:
                return c
    blob = f"{(title or '').lower()}\n{(excerpt or '').lower()}"
    best: CampaignDef | None = None
    best_hits = 0
    for campaign in campaigns:
        if not campaign.enabled:
            continue
        hits = sum(1 for kw in campaign.keywords if kw.lower() in blob)
        if hits > best_hits:
            best = campaign
            best_hits = hits
    return best if best_hits > 0 else None
