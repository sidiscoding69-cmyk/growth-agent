"""Manual URL intake API (loopback dashboard)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.config.loader import load_app_config
from app.db.session import init_db, session_scope
from app.services.manual_intake import ingest_manual_url

router = APIRouter(tags=["intake"])


class IntakeRequest(BaseModel):
    platform: str = Field(..., min_length=2, max_length=32)
    url: str = Field(..., min_length=12)
    title: str | None = None
    excerpt: str | None = None
    campaign_id: str | None = None
    community_name: str | None = None
    notes: str | None = None


@router.post("/intake")
def create_intake(body: IntakeRequest) -> dict[str, Any]:
    config = load_app_config()
    init_db()
    with session_scope() as session:
        result = ingest_manual_url(
            session,
            config,
            platform=body.platform,
            url=body.url,
            title=body.title,
            excerpt=body.excerpt,
            campaign_id=body.campaign_id,
            community_name=body.community_name,
            notes=body.notes,
        )
    if result.status == "error":
        raise HTTPException(status_code=400, detail=result.errors or ["intake failed"])
    if result.status == "blocked":
        raise HTTPException(status_code=403, detail=result.errors or ["intake blocked"])
    return result.to_dict()
