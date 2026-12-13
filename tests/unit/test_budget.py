"""Shared ModelBudgetManager hard-cap enforcement."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.config.schema import CloudQualityConfig
from app.db.models import BatchRun, utcnow
from app.db.session import init_db, reset_engine, session_scope
from app.services.cost_control import BudgetExhausted, ModelBudgetManager, estimate_cost


def _ensure_run(session, run_id: str) -> None:
    if session.get(BatchRun, run_id) is None:
        session.add(
            BatchRun(
                id=run_id,
                batch_name="manual",
                status="running",
                dry_run=True,
                started_at=utcnow(),
            )
        )
        session.flush()


def _mgr(session, run_id: str = "run-test") -> ModelBudgetManager:
    _ensure_run(session, run_id)
    cfg = CloudQualityConfig(
        max_spend_usd_per_run=0.20,
        max_spend_usd_per_day=0.60,
        max_spend_usd_per_month=15.00,
        input_usd_per_million=0.25,
        output_usd_per_million=1.50,
    )
    return ModelBudgetManager(session, cfg, run_id=run_id, timezone_name="Asia/Kolkata")


def test_estimate_matches_plan_math() -> None:
    est = estimate_cost(
        input_tokens=4000,
        output_tokens=600,
        input_usd_per_million=0.25,
        output_usd_per_million=1.50,
    )
    # 0.001 + 0.0009 = 0.0019
    assert est.estimated_usd == pytest.approx(0.0019, abs=1e-6)


def test_reserve_and_commit(tmp_path: Path) -> None:
    reset_engine()
    db = tmp_path / "budget.sqlite"
    init_db(db)
    with session_scope(db) as session:
        mgr = _mgr(session)
        est = mgr.estimate_for_quality_item()
        res = mgr.reserve(est, purpose="cloud_quality_review")
        snap = mgr.snapshot()
        assert snap.run_reserved == pytest.approx(est.estimated_usd)
        mgr.commit(
            res.id,
            actual_usd=0.0015,
            prompt_tokens=1000,
            completion_tokens=200,
            provider="openrouter",
            model="google/gemini-3.1-flash-lite",
            purpose="cloud_quality_review",
            latency_ms=100,
        )
        snap2 = mgr.snapshot()
        assert snap2.run_reserved == pytest.approx(0.0)
        assert snap2.run_spent == pytest.approx(0.0015)
    reset_engine()


def test_run_cap_blocks_before_request(tmp_path: Path) -> None:
    reset_engine()
    db = tmp_path / "budget2.sqlite"
    init_db(db)
    with session_scope(db) as session:
        mgr = _mgr(session, run_id="run-cap")
        # Burn the run budget with a large fake reservation via repeated commits
        est = estimate_cost(
            input_tokens=400_000,
            output_tokens=100_000,
            input_usd_per_million=0.25,
            output_usd_per_million=1.50,
        )
        # ~0.25 estimated — above 0.20 run cap
        with pytest.raises(BudgetExhausted) as exc:
            mgr.reserve(est, purpose="cloud_quality_review")
        assert exc.value.period == "run"
    reset_engine()


def test_release_returns_reservation(tmp_path: Path) -> None:
    reset_engine()
    db = tmp_path / "budget3.sqlite"
    init_db(db)
    with session_scope(db) as session:
        mgr = _mgr(session, run_id="run-release")
        est = mgr.estimate_for_quality_item()
        res = mgr.reserve(est, purpose="jev_decision")
        mgr.release(res.id)
        assert mgr.snapshot().run_reserved == pytest.approx(0.0)
    reset_engine()
