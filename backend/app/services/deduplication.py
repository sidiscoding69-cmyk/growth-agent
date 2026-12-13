"""Deterministic deduplication across adapters and prior engagements."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Engagement, Opportunity
from app.services.normalization import content_hash


@dataclass
class DedupDecision:
    is_duplicate: bool
    reason: str | None = None
    existing_opportunity_id: str | None = None
    duplicate_group_id: str | None = None


class DeduplicationService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def check_new(
        self,
        *,
        canonical_source_key: str,
        title: str | None,
        content_excerpt: str | None,
    ) -> DedupDecision:
        # 1) Exact canonical source key (includes external id or URL digest)
        existing = self.session.execute(
            select(Opportunity).where(Opportunity.canonical_source_key == canonical_source_key)
        ).scalar_one_or_none()
        if existing is not None:
            return DedupDecision(
                True,
                reason="canonical_source_key",
                existing_opportunity_id=existing.id,
                duplicate_group_id=existing.duplicate_group_id or existing.id,
            )

        # 2) Already engaged (one team contribution per source)
        engaged = self.session.execute(
            select(Engagement).where(Engagement.canonical_source_key == canonical_source_key)
        ).scalar_one_or_none()
        if engaged is not None:
            return DedupDecision(
                True,
                reason="prior_engagement",
                existing_opportunity_id=engaged.opportunity_id,
            )

        # 3) Soft content hash match against recent opportunities (same title+excerpt)
        digest = content_hash(title, content_excerpt)
        recent = self.session.execute(select(Opportunity).limit(500)).scalars().all()
        for opp in recent:
            if content_hash(opp.title, opp.content_excerpt) == digest:
                return DedupDecision(
                    True,
                    reason="content_hash",
                    existing_opportunity_id=opp.id,
                    duplicate_group_id=opp.duplicate_group_id or opp.id,
                )

        return DedupDecision(False)

    def filter_raw_items(self, items: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Return (unique, duplicates) preserving first sighting order within the batch."""
        seen_keys: set[str] = set()
        seen_hashes: set[str] = set()
        unique: list[dict[str, Any]] = []
        dupes: list[dict[str, Any]] = []
        for item in items:
            key = item["canonical_source_key"]
            digest = content_hash(item.get("title"), item.get("content_excerpt"))
            if key in seen_keys or digest in seen_hashes:
                dupes.append(item)
                continue
            decision = self.check_new(
                canonical_source_key=key,
                title=item.get("title"),
                content_excerpt=item.get("content_excerpt"),
            )
            if decision.is_duplicate:
                dupes.append({**item, "_dedup": decision.reason})
                continue
            seen_keys.add(key)
            seen_hashes.add(digest)
            unique.append(item)
        return unique, dupes
