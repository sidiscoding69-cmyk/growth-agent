"""Campaign management API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.config.loader import load_app_config
from app.db.models import Campaign, utcnow
from app.db.seed import seed_from_config
from app.db.session import init_db, session_scope

router = APIRouter(tags=["campaigns"])


class CampaignUpdate(BaseModel):
    name: str | None = None
    objective: str | None = None
    enabled: bool | None = None
    platforms: list[str] | None = None
    topics: list[str] | None = None
    keywords: list[str] | None = None
    include_terms: list[str] | None = None
    exclude_terms: list[str] | None = None
    priority: str | None = None
    freshness_days: int | None = Field(None, ge=1, le=90)


def _serialize(c: Campaign) -> dict[str, Any]:
    return {
        "id": c.id,
        "name": c.name,
        "objective": c.objective,
        "enabled": c.enabled,
        "platforms": c.platforms or [],
        "topics": c.topics or [],
        "keywords": c.keywords or [],
        "include_terms": c.include_terms or [],
        "exclude_terms": c.exclude_terms or [],
        "priority": c.priority,
        "freshness_days": c.freshness_days,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


@router.get("/campaigns")
def list_campaigns() -> dict[str, Any]:
    init_db()
    config = load_app_config()
    with session_scope() as session:
        seed_from_config(session, config)
        rows = session.execute(select(Campaign).order_by(Campaign.name)).scalars().all()
        return {"campaigns": [_serialize(c) for c in rows]}


@router.patch("/campaigns/{campaign_id}")
def update_campaign(campaign_id: str, body: CampaignUpdate) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        campaign = session.get(Campaign, campaign_id)
        if campaign is None:
            raise HTTPException(404, "Campaign not found")
        data = body.model_dump(exclude_unset=True)
        for key, value in data.items():
            setattr(campaign, key, value)
        campaign.updated_at = utcnow()
        session.flush()
        return _serialize(campaign)
