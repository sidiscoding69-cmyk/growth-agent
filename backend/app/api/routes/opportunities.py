"""Review queue + Open & Copy publishing API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from app.db.models import Engagement, Opportunity, utcnow
from app.db.session import init_db, session_scope
from app.services.publishing_workflow import (
    approve_draft,
    mark_not_posted,
    mark_posted,
    open_and_copy,
)

router = APIRouter(tags=["opportunities"])


class DraftUpdate(BaseModel):
    draft_text: str = Field(..., min_length=1)
    assigned_team_identity_id: str | None = None


class OpenCopyRequest(BaseModel):
    identity_id: str
    dry_run: bool = False


class MarkPostedRequest(BaseModel):
    identity_id: str | None = None
    posted_url: str | None = None
    posted_comment_id: str | None = None


class NotPostedRequest(BaseModel):
    reason: str = Field(..., min_length=2)


def _serialize(opp: Opportunity, engagement: Engagement | None = None) -> dict[str, Any]:
    return {
        "id": opp.id,
        "platform": opp.platform,
        "source_adapter": opp.source_adapter,
        "source_url": opp.source_url,
        "canonical_source_key": opp.canonical_source_key,
        "author_display_name": opp.author_display_name,
        "community_name": opp.community_name,
        "title": opp.title,
        "content_excerpt": opp.content_excerpt,
        "published_at": opp.published_at.isoformat() if opp.published_at else None,
        "discovered_at": opp.discovered_at.isoformat() if opp.discovered_at else None,
        "campaign_id": opp.campaign_id,
        "relevance_score": opp.relevance_score,
        "conversation_score": opp.conversation_score,
        "engagement_quality_score": opp.engagement_quality_score,
        "promotion_suitability_score": opp.promotion_suitability_score,
        "overall_score": opp.overall_score,
        "reason_selected": opp.reason_selected,
        "recommended_action": opp.recommended_action,
        "draft_text": opp.draft_text,
        "disclosure_required": opp.disclosure_required,
        "promotion_allowed": opp.promotion_allowed,
        "review_status": opp.review_status,
        "assigned_team_identity_id": opp.assigned_team_identity_id,
        "cloud_quality_pass": opp.cloud_quality_pass,
        "run_id": opp.run_id,
        "updated_at": opp.updated_at.isoformat() if opp.updated_at else None,
        "engagement": {
            "id": engagement.id,
            "posted_status": engagement.posted_status,
            "opened_at": engagement.opened_at.isoformat() if engagement.opened_at else None,
            "posted_at": engagement.posted_at.isoformat() if engagement.posted_at else None,
            "posted_url": engagement.posted_url,
            "not_posted_reason": engagement.not_posted_reason,
            "team_identity_id": engagement.team_identity_id,
        }
        if engagement
        else None,
    }


@router.get("/opportunities")
def list_opportunities(
    status: str | None = Query(None),
    platform: str | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        stmt = select(Opportunity).order_by(Opportunity.overall_score.desc())
        if status:
            stmt = stmt.where(Opportunity.review_status == status)
        else:
            stmt = stmt.where(
                Opportunity.review_status.in_(
                    ["new", "drafted", "approved", "opened", "needs_review"]
                )
            )
        if platform:
            stmt = stmt.where(Opportunity.platform == platform)
        stmt = stmt.limit(limit)
        rows = list(session.execute(stmt).scalars().all())
        eng_map: dict[str, Engagement] = {}
        if rows:
            eng_rows = session.execute(
                select(Engagement).where(
                    Engagement.opportunity_id.in_([r.id for r in rows])
                )
            ).scalars().all()
            eng_map = {e.opportunity_id: e for e in eng_rows}
        return {
            "opportunities": [_serialize(r, eng_map.get(r.id)) for r in rows],
            "count": len(rows),
        }


@router.get("/opportunities/{opportunity_id}")
def get_opportunity(opportunity_id: str) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        opp = session.get(Opportunity, opportunity_id)
        if opp is None:
            raise HTTPException(404, "Opportunity not found")
        eng = session.execute(
            select(Engagement).where(Engagement.opportunity_id == opportunity_id)
        ).scalars().first()
        return _serialize(opp, eng)


@router.patch("/opportunities/{opportunity_id}")
def update_opportunity(opportunity_id: str, body: DraftUpdate) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        opp = session.get(Opportunity, opportunity_id)
        if opp is None:
            raise HTTPException(404, "Opportunity not found")
        opp.draft_text = body.draft_text
        if body.assigned_team_identity_id is not None:
            opp.assigned_team_identity_id = body.assigned_team_identity_id
        if opp.review_status in {"new", "drafted"}:
            opp.review_status = "drafted"
        opp.updated_at = utcnow()
        session.flush()
        eng = session.execute(
            select(Engagement).where(Engagement.opportunity_id == opportunity_id)
        ).scalars().first()
        return _serialize(opp, eng)


@router.post("/opportunities/{opportunity_id}/approve")
def approve(opportunity_id: str) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        result = approve_draft(session, opportunity_id)
        if result.status == "not_found":
            raise HTTPException(404, result.message)
        if not result.ok:
            raise HTTPException(400, result.message)
        opp = session.get(Opportunity, opportunity_id)
        eng = session.execute(
            select(Engagement).where(Engagement.opportunity_id == opportunity_id)
        ).scalars().first()
        return {"result": result.to_dict(), "opportunity": _serialize(opp, eng)}  # type: ignore[arg-type]


@router.post("/opportunities/{opportunity_id}/reject")
def reject(opportunity_id: str) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        opp = session.get(Opportunity, opportunity_id)
        if opp is None:
            raise HTTPException(404, "Opportunity not found")
        opp.review_status = "rejected"
        opp.updated_at = utcnow()
        session.flush()
        return {"ok": True, "status": "rejected", "opportunity": _serialize(opp)}


@router.post("/opportunities/{opportunity_id}/stale")
def mark_stale(opportunity_id: str) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        opp = session.get(Opportunity, opportunity_id)
        if opp is None:
            raise HTTPException(404, "Opportunity not found")
        opp.review_status = "stale"
        opp.updated_at = utcnow()
        session.flush()
        return {"ok": True, "status": "stale", "opportunity": _serialize(opp)}


@router.post("/opportunities/{opportunity_id}/open-and-copy")
def open_copy(opportunity_id: str, body: OpenCopyRequest) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        result = open_and_copy(
            session,
            opportunity_id=opportunity_id,
            identity_id=body.identity_id,
            dry_run=body.dry_run,
        )
        if result.status == "not_found":
            raise HTTPException(404, result.message)
        if not result.ok:
            raise HTTPException(400, result.message)
        opp = session.get(Opportunity, opportunity_id)
        eng = session.execute(
            select(Engagement).where(Engagement.opportunity_id == opportunity_id)
        ).scalars().first()
        return {"result": result.to_dict(), "opportunity": _serialize(opp, eng)}  # type: ignore[arg-type]


@router.post("/opportunities/{opportunity_id}/mark-posted")
def posted(opportunity_id: str, body: MarkPostedRequest) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        result = mark_posted(
            session,
            opportunity_id=opportunity_id,
            identity_id=body.identity_id,
            posted_url=body.posted_url,
            posted_comment_id=body.posted_comment_id,
        )
        if result.status == "not_found":
            raise HTTPException(404, result.message)
        if not result.ok:
            raise HTTPException(400, result.message)
        opp = session.get(Opportunity, opportunity_id)
        eng = session.execute(
            select(Engagement).where(Engagement.opportunity_id == opportunity_id)
        ).scalars().first()
        return {"result": result.to_dict(), "opportunity": _serialize(opp, eng)}  # type: ignore[arg-type]


@router.post("/opportunities/{opportunity_id}/not-posted")
def not_posted(opportunity_id: str, body: NotPostedRequest) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        result = mark_not_posted(session, opportunity_id=opportunity_id, reason=body.reason)
        if result.status == "not_found":
            raise HTTPException(404, result.message)
        if not result.ok:
            raise HTTPException(400, result.message)
        opp = session.get(Opportunity, opportunity_id)
        eng = session.execute(
            select(Engagement).where(Engagement.opportunity_id == opportunity_id)
        ).scalars().first()
        return {"result": result.to_dict(), "opportunity": _serialize(opp, eng)}  # type: ignore[arg-type]
