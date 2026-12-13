"""Today overview endpoint."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter
from sqlalchemy import func, select

from app.config.loader import load_app_config, load_env_settings
from app.db.models import (
    BatchRun,
    CloudSpendLedger,
    Engagement,
    Opportunity,
    TeamIdentity,
    TrendBrief,
)
from app.db.seed import seed_from_config
from app.db.session import init_db, session_scope
from app.services.doctor import run_doctor

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/today")
def today_overview() -> dict[str, Any]:
    init_db()
    config = load_app_config()
    settings = load_env_settings()
    doctor = run_doctor().to_dict()

    with session_scope() as session:
        seed_from_config(session, config)

        last_run = session.execute(
            select(BatchRun).order_by(BatchRun.created_at.desc()).limit(1)
        ).scalars().first()

        status_counts = dict(
            session.execute(
                select(Opportunity.review_status, func.count()).group_by(Opportunity.review_status)
            ).all()
        )
        platform_counts = dict(
            session.execute(
                select(Opportunity.platform, func.count()).group_by(Opportunity.platform)
            ).all()
        )
        engagement_counts = dict(
            session.execute(
                select(Engagement.posted_status, func.count()).group_by(Engagement.posted_status)
            ).all()
        )

        awaiting = int(
            sum(
                status_counts.get(s, 0)
                for s in ("new", "drafted", "needs_review")
            )
        )
        approved = int(status_counts.get("approved", 0))
        opened = int(status_counts.get("opened", 0) + engagement_counts.get("opened", 0))
        posted = int(status_counts.get("posted", 0) + engagement_counts.get("posted", 0))

        identities = session.execute(select(TeamIdentity)).scalars().all()
        enabled_identities = sum(1 for i in identities if i.is_enabled and i.consent_confirmed)

        today_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        day_spend = session.execute(
            select(CloudSpendLedger).where(
                CloudSpendLedger.period_type == "day",
                CloudSpendLedger.period_key == today_key,
            )
        ).scalars().first()
        month_key = datetime.now(timezone.utc).strftime("%Y-%m")
        month_spend = session.execute(
            select(CloudSpendLedger).where(
                CloudSpendLedger.period_type == "month",
                CloudSpendLedger.period_key == month_key,
            )
        ).scalars().first()

        brief = session.execute(
            select(TrendBrief).order_by(TrendBrief.created_at.desc()).limit(1)
        ).scalars().first()

        return {
            "next_batches": [
                {"name": "morning", "window": "IST morning"},
                {"name": "afternoon", "window": "IST afternoon"},
                {"name": "evening", "window": "IST evening"},
            ],
            "last_run": {
                "id": last_run.id,
                "batch_name": last_run.batch_name,
                "status": last_run.status,
                "dry_run": last_run.dry_run,
                "started_at": last_run.started_at.isoformat() if last_run.started_at else None,
                "ended_at": last_run.ended_at.isoformat() if last_run.ended_at else None,
                "warnings": last_run.warnings or [],
                "adapter_statuses": last_run.adapter_statuses or {},
            }
            if last_run
            else None,
            "funnel": {
                "awaiting_review": awaiting,
                "approved": approved,
                "opened": opened,
                "posted": posted,
                "by_status": {k: int(v) for k, v in status_counts.items()},
                "by_platform": {k: int(v) for k, v in platform_counts.items()},
            },
            "identities": {
                "total": len(identities),
                "enabled": enabled_identities,
            },
            "spend": {
                "day_actual_usd": float(day_spend.actual_usd) if day_spend else 0.0,
                "day_reserved_usd": float(day_spend.reserved_usd) if day_spend else 0.0,
                "month_actual_usd": float(month_spend.actual_usd) if month_spend else 0.0,
                "limits": {
                    "run": 0.20,
                    "day": 0.60,
                    "month": 15.0,
                },
            },
            "trend_brief": {
                "brief_date": brief.brief_date,
                "topic_count": len(brief.topics or []),
                "topics": (brief.topics or [])[:8],
            }
            if brief
            else None,
            "doctor": doctor,
            "bind": settings.oldo_bind_host,
            "auto_post_supported": False,
        }
