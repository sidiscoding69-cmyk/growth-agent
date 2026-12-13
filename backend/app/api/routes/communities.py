"""Community rules management API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.db.models import CommunityRule, utcnow
from app.db.session import init_db, session_scope

router = APIRouter(tags=["communities"])


class CommunityCreate(BaseModel):
    platform: str = Field(..., min_length=2, max_length=32)
    community_name: str = Field(..., min_length=1, max_length=256)
    rule_excerpt: str | None = None
    rule_source_url: str | None = None
    promotion_policy: str = "unknown"


class CommunityUpdate(BaseModel):
    rule_excerpt: str | None = None
    rule_source_url: str | None = None
    promotion_policy: str | None = None


def _serialize(row: CommunityRule) -> dict[str, Any]:
    return {
        "id": row.id,
        "platform": row.platform,
        "community_name": row.community_name,
        "rule_excerpt": row.rule_excerpt,
        "rule_source_url": row.rule_source_url,
        "promotion_policy": row.promotion_policy,
        "last_checked_at": row.last_checked_at.isoformat() if row.last_checked_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/communities")
def list_communities() -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        rows = session.execute(
            select(CommunityRule).order_by(CommunityRule.platform, CommunityRule.community_name)
        ).scalars().all()
        return {"communities": [_serialize(r) for r in rows]}


@router.post("/communities")
def create_community(body: CommunityCreate) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        existing = session.execute(
            select(CommunityRule).where(
                CommunityRule.platform == body.platform,
                CommunityRule.community_name == body.community_name,
            )
        ).scalars().first()
        if existing is not None:
            raise HTTPException(409, "Community already exists")
        row = CommunityRule(
            platform=body.platform,
            community_name=body.community_name,
            rule_excerpt=body.rule_excerpt,
            rule_source_url=body.rule_source_url,
            promotion_policy=body.promotion_policy,
            last_checked_at=utcnow(),
        )
        session.add(row)
        session.flush()
        return _serialize(row)


@router.patch("/communities/{community_id}")
def update_community(community_id: str, body: CommunityUpdate) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        row = session.get(CommunityRule, community_id)
        if row is None:
            raise HTTPException(404, "Community not found")
        data = body.model_dump(exclude_unset=True)
        for key, value in data.items():
            setattr(row, key, value)
        row.last_checked_at = utcnow()
        session.flush()
        return _serialize(row)
