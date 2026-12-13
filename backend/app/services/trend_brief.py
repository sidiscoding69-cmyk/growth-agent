"""Persist and reuse the daily Last30Days TrendBrief."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import TrendBrief, new_id, utcnow


def today_ist(timezone_name: str = "Asia/Kolkata") -> str:
    return datetime.now(ZoneInfo(timezone_name)).strftime("%Y-%m-%d")


def save_trend_brief(
    session: Session,
    *,
    brief_date: str,
    run_id: str | None,
    topics: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
    research_brief: str | None,
    raw_artifact_path: str | None,
) -> TrendBrief:
    existing = session.execute(
        select(TrendBrief).where(TrendBrief.brief_date == brief_date)
    ).scalar_one_or_none()
    if existing is None:
        row = TrendBrief(
            id=new_id(),
            brief_date=brief_date,
            run_id=run_id,
            topics=topics,
            evidence=evidence,
            research_brief=research_brief,
            raw_artifact_path=raw_artifact_path,
        )
        session.add(row)
        session.flush()
        return row
    existing.run_id = run_id
    existing.topics = topics
    existing.evidence = evidence
    existing.research_brief = research_brief
    existing.raw_artifact_path = raw_artifact_path
    session.flush()
    return existing


def load_trend_brief(session: Session, brief_date: str) -> TrendBrief | None:
    return session.execute(
        select(TrendBrief).where(TrendBrief.brief_date == brief_date)
    ).scalar_one_or_none()


def load_latest_trend_brief(session: Session) -> TrendBrief | None:
    return session.execute(
        select(TrendBrief).order_by(TrendBrief.brief_date.desc()).limit(1)
    ).scalar_one_or_none()
