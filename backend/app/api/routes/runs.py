"""Batch run history and analytics API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app.db.models import AdapterRun, AuditEvent, BatchRun, ModelCall, TrendBrief
from app.db.session import init_db, session_scope

router = APIRouter(tags=["runs"])


@router.get("/runs")
def list_runs(limit: int = Query(50, ge=1, le=200)) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        rows = session.execute(
            select(BatchRun).order_by(BatchRun.created_at.desc()).limit(limit)
        ).scalars().all()
        return {
            "runs": [
                {
                    "id": r.id,
                    "batch_name": r.batch_name,
                    "status": r.status,
                    "dry_run": r.dry_run,
                    "started_at": r.started_at.isoformat() if r.started_at else None,
                    "ended_at": r.ended_at.isoformat() if r.ended_at else None,
                    "warnings": r.warnings or [],
                    "errors": r.errors or [],
                    "adapter_statuses": r.adapter_statuses or {},
                    "prompt_version_ids": r.prompt_version_ids or [],
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]
        }


@router.get("/runs/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        run = session.get(BatchRun, run_id)
        if run is None:
            raise HTTPException(404, "Run not found")
        adapters = session.execute(
            select(AdapterRun).where(AdapterRun.run_id == run_id)
        ).scalars().all()
        models = session.execute(
            select(ModelCall).where(ModelCall.run_id == run_id)
        ).scalars().all()
        return {
            "id": run.id,
            "batch_name": run.batch_name,
            "status": run.status,
            "dry_run": run.dry_run,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "ended_at": run.ended_at.isoformat() if run.ended_at else None,
            "stage_timings": run.stage_timings or {},
            "adapter_statuses": run.adapter_statuses or {},
            "warnings": run.warnings or [],
            "errors": run.errors or [],
            "prompt_version_ids": run.prompt_version_ids or [],
            "adapters": [
                {
                    "name": a.adapter_name,
                    "version": a.adapter_version,
                    "status": a.status,
                    "result_count": a.result_count,
                    "failure_details": a.failure_details,
                }
                for a in adapters
            ],
            "model_calls": [
                {
                    "provider": m.provider,
                    "model": m.model,
                    "purpose": m.purpose,
                    "estimated_cost_usd": m.estimated_cost_usd,
                    "actual_cost_usd": m.actual_cost_usd,
                    "status": m.status,
                    "prompt_tokens": m.prompt_tokens,
                    "completion_tokens": m.completion_tokens,
                }
                for m in models
            ],
        }


@router.get("/trends")
def get_trends() -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        brief = session.execute(
            select(TrendBrief).order_by(TrendBrief.created_at.desc()).limit(1)
        ).scalars().first()
        if brief is None:
            return {"brief": None, "topics": [], "evidence": []}
        return {
            "brief": {
                "id": brief.id,
                "brief_date": brief.brief_date,
                "research_brief": brief.research_brief,
                "created_at": brief.created_at.isoformat() if brief.created_at else None,
            },
            "topics": brief.topics or [],
            "evidence": brief.evidence or [],
        }


@router.get("/audit")
def list_audit(limit: int = Query(100, ge=1, le=500)) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        rows = session.execute(
            select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(limit)
        ).scalars().all()
        return {
            "events": [
                {
                    "id": e.id,
                    "action": e.action,
                    "object_type": e.object_type,
                    "object_id": e.object_id,
                    "identity_id": e.identity_id,
                    "result": e.result,
                    "details": e.details or {},
                    "created_at": e.created_at.isoformat() if e.created_at else None,
                }
                for e in rows
            ]
        }
