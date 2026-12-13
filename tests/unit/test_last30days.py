"""Last30Days adapter, env isolation, morning-only TrendBrief."""

from __future__ import annotations

import json
from pathlib import Path

from app.adapters.last30days import (
    CLOUD_KEY_ENV_VARS,
    Last30DaysAdapter,
    isolated_env,
    parse_discovery_json,
)
from app.db.session import reset_engine, session_scope
from app.orchestrator.locks import RunLock
from app.orchestrator.runner import BatchRunner
from app.paths import integrations_dir, project_root
from app.services.trend_brief import load_trend_brief, today_ist


def test_isolated_env_strips_cloud_keys(monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai")
    monkeypatch.setenv("EXCLUDE_SOURCES", "tiktok")
    env = isolated_env(exclude_reddit=True, force_local_reasoning=True)
    for key in CLOUD_KEY_ENV_VARS:
        assert key not in env
    assert env["LAST30DAYS_REASONING_PROVIDER"] == "local"
    assert "reddit" in env["EXCLUDE_SOURCES"].split(",")
    assert "tiktok" in env["EXCLUDE_SOURCES"].split(",")


def test_parse_discovery_strips_reddit_urls() -> None:
    path = project_root() / "tests" / "fixtures" / "last30days_discovery.json"
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    brief = parse_discovery_json(payload)
    assert brief["kind"] == "discovery"
    assert brief["schema_version"].startswith("1.")
    assert brief["topics"]
    for ev in brief["evidence"]:
        assert "reddit.com" not in ev["url"].lower()


def test_dry_run_adapter() -> None:
    result = Last30DaysAdapter().discover(dry_run=True)
    assert result.status == "dry_run"
    assert result.metadata and "brief" in result.metadata
    assert (result.metadata["brief"]["topics"])


def test_pin_checkout_and_license() -> None:
    repo = integrations_dir() / "last30days" / "repo"
    assert repo.exists()
    license_text = (repo / "LICENSE").read_text(encoding="utf-8")
    assert "MIT" in license_text
    script = repo / "skills" / "last30days" / "scripts" / "last30days.py"
    assert script.exists()


def test_preflight_runs_on_windows() -> None:
    """Actual upstream preflight — verified native Windows Python engine."""
    result = Last30DaysAdapter().preflight()
    assert result.status == "ok", result.errors
    assert result.metadata and result.metadata.get("isolated_cloud_keys") is True


def test_morning_creates_brief_afternoon_reuses(tmp_path: Path) -> None:
    reset_engine()
    db = tmp_path / "l30.sqlite"
    lock_path = tmp_path / "run.lock"

    morning = BatchRunner(db_path=db, lock=RunLock(lock_path), use_local_model=False)
    m = morning.run(batch_name="morning", dry_run=True)
    assert m.status == "completed"
    assert m.trend_brief.get("action") == "created"
    assert m.trend_brief.get("topic_count", 0) >= 1

    with session_scope(db) as session:
        row = load_trend_brief(session, today_ist())
        assert row is not None
        assert len(row.topics) >= 1

    afternoon = BatchRunner(db_path=db, lock=RunLock(lock_path), use_local_model=False)
    a = afternoon.run(batch_name="afternoon", dry_run=True)
    assert a.status == "completed"
    assert a.trend_brief.get("action") == "reused"
    assert any("Reusing TrendBrief" in w for w in a.warnings)
    assert a.trend_brief["brief_date"] == m.trend_brief["brief_date"]
    reset_engine()
