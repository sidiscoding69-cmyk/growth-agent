"""SocAI + Jev Instagram adapter: allowlist, fixture parse, provider choice, dry-run."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.adapters.jev_social import (
    FORBIDDEN_ACTION_KINDS,
    PINNED_JEV_COMMIT,
    PINNED_JEV_RELEASE,
    READ_ONLY_ACTION_KINDS,
    JevSocialAdapter,
    build_child_env,
    choose_decision_provider,
    goal_is_safe,
    parse_jev_run,
    strip_sensitive_fields,
)
from app.config.loader import load_app_config
from app.db.session import reset_engine, session_scope
from app.orchestrator.locks import RunLock
from app.orchestrator.runner import BatchRunner
from app.paths import integrations_dir, project_root
from app.services.cost_control import ModelBudgetManager
from app.db.models import BatchRun, utcnow
from app.db.session import init_db


def test_goal_rejects_write_intents() -> None:
    ok, _ = goal_is_safe("Find anime theory posts on Instagram and read comments")
    assert ok
    bad, reason = goal_is_safe("Find the post and leave a comment promoting Oldo")
    assert not bad
    assert "write" in reason.lower() or "engagement" in reason.lower()


def test_read_only_allowlist_has_no_write_ops() -> None:
    assert "comment" in FORBIDDEN_ACTION_KINDS
    assert "post" in FORBIDDEN_ACTION_KINDS
    assert "search" in READ_ONLY_ACTION_KINDS
    assert "read_post" in READ_ONLY_ACTION_KINDS
    assert FORBIDDEN_ACTION_KINDS.isdisjoint(READ_ONLY_ACTION_KINDS)


def test_parse_fixture_run() -> None:
    path = project_root() / "tests" / "fixtures" / "jev_instagram_run.json"
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    normalized = parse_jev_run(payload)
    assert normalized["status"] == "completed"
    assert normalized["forbidden_actions_seen"] == []
    assert len(normalized["items"]) >= 2
    assert all(i["platform"] == "instagram" for i in normalized["items"])
    assert all(i["source_adapter"] == "jev_social" for i in normalized["items"])
    assert any(i["source_metadata"]["detail_read"] for i in normalized["items"])
    assert normalized["operation_history"]
    kinds = {op["kind"] for op in normalized["operation_history"]}
    assert "search" in kinds
    assert "read_post" in kinds
    assert "comment" not in kinds


def test_parse_flags_forbidden_action() -> None:
    payload = {
        "status": "completed",
        "stopReason": "done",
        "actions": [{"action": {"kind": "comment", "target": "https://www.instagram.com/p/x/"}}],
        "result": {"items": []},
    }
    normalized = parse_jev_run(payload)
    assert "comment" in normalized["forbidden_actions_seen"]


def test_strip_sensitive_fields() -> None:
    cleaned = strip_sensitive_fields(
        {
            "url": "https://www.instagram.com/p/x/",
            "local_path": "/tmp/secret",
            "cookies": [{"name": "sid", "value": "x"}],
            "nested": {"api_key": "sk", "caption": "ok"},
        }
    )
    assert cleaned["url"].startswith("https://")
    assert "local_path" not in cleaned
    assert "cookies" not in cleaned
    assert "api_key" not in cleaned["nested"]
    assert cleaned["nested"]["caption"] == "ok"


def test_choose_provider_prefers_kev() -> None:
    choice = choose_decision_provider(
        local_kev_enabled=True,
        openrouter_enabled=True,
        openrouter_key_present=True,
        preferred="local_kev",
        kev_probe={"ok": True},
    )
    assert choice.provider == "local_kev"
    assert choice.inject_openrouter_key is False
    assert choice.env_updates["OPENROUTER_REPORT_MODEL"] == "off"
    assert "JEV_SOCIAL_SYSTEM_ONE_URL" in choice.env_updates


def test_choose_provider_falls_back_to_openrouter() -> None:
    choice = choose_decision_provider(
        local_kev_enabled=True,
        openrouter_enabled=True,
        openrouter_key_present=True,
        preferred="local_kev",
        kev_probe={"ok": False, "reason": "refused"},
    )
    assert choice.provider == "openrouter"
    assert choice.inject_openrouter_key is True


def test_choose_provider_none_when_budget_path_unavailable() -> None:
    choice = choose_decision_provider(
        local_kev_enabled=False,
        openrouter_enabled=True,
        openrouter_key_present=False,
        preferred="local_kev",
        kev_probe={"ok": False},
    )
    assert choice.provider == "none"


def test_build_child_env_does_not_leak_key_to_kev(monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-should-not-leak")
    choice = choose_decision_provider(
        local_kev_enabled=True,
        openrouter_enabled=True,
        openrouter_key_present=True,
        kev_probe={"ok": True},
    )
    env = build_child_env(choice=choice, openrouter_api_key="sk-should-not-leak")
    assert "OPENROUTER_API_KEY" not in env
    assert env["OPENROUTER_REPORT_MODEL"] == "off"
    assert env["SOCAI_TELEMETRY"] == "0"


def test_dry_run_adapter() -> None:
    result = JevSocialAdapter().discover(dry_run=True)
    assert result.status == "dry_run"
    assert len(result.items) >= 1
    assert result.metadata and result.metadata.get("read_only") is True
    assert result.metadata["pin"]["jev"] == PINNED_JEV_RELEASE


def test_docker_live_returns_needs_setup() -> None:
    result = JevSocialAdapter(in_docker=True).discover(dry_run=False)
    assert result.status == "needs_setup"
    assert any("host" in e.lower() for e in result.errors)


def test_pin_checkout_and_license() -> None:
    repo = integrations_dir() / "socai-jev" / "repo"
    assert repo.exists()
    license_text = (repo / "LICENSE").read_text(encoding="utf-8")
    assert "MIT" in license_text
    meta = json.loads((repo / "package.json").read_text(encoding="utf-8"))
    assert meta["version"] == "0.1.13"
    # Prefer git rev-parse when available (host); Docker image may omit git.
    import shutil
    import subprocess

    if shutil.which("git") and (repo / ".git").exists():
        commit = subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True
        ).strip()
        assert commit == PINNED_JEV_COMMIT
    pin_note = integrations_dir() / "socai-jev" / "socai" / "PIN.md"
    assert pin_note.exists()
    assert "v0.6.18" in pin_note.read_text(encoding="utf-8")


def test_config_enforces_instagram_only_and_read_only() -> None:
    cfg = load_app_config()
    assert cfg.integrations.jev_social.read_only is True
    assert cfg.integrations.jev_social.platforms_allowed == ["instagram"]
    assert cfg.models.jev.cloud_fallback_model == "google/gemini-3.1-flash-lite"


def test_jev_budget_estimate_shares_ledger(tmp_path: Path) -> None:
    reset_engine()
    db = tmp_path / "jev_budget.sqlite"
    init_db(db)
    cfg = load_app_config()
    with session_scope(db) as session:
        run = BatchRun(
            id="jev-budget-run",
            batch_name="manual",
            status="running",
            dry_run=True,
            started_at=utcnow(),
        )
        session.add(run)
        session.flush()
        budget = ModelBudgetManager(session, cfg.models.cloud_quality, run_id=run.id)
        estimate = budget.estimate_for_jev_decision_steps(8)
        assert estimate.estimated_usd > 0
        reservation = budget.reserve(estimate, purpose="jev_decision_fallback")
        budget.release(reservation.id)
        snap = budget.snapshot()
        assert snap.run_reserved == 0
    reset_engine()


def test_dry_run_batch_includes_jev_instagram(tmp_path: Path) -> None:
    reset_engine()
    db = tmp_path / "jev_batch.sqlite"
    lock = RunLock(tmp_path / "run.lock")
    runner = BatchRunner(db_path=db, lock=lock, use_local_model=False)
    result = runner.run(batch_name="manual", dry_run=True)
    assert result.status == "completed"
    assert result.budget.get("run_spent", 0) == 0
    discovery = result.stage_timings.get("discovery", {})
    # adapter statuses live on batch; also check opportunities
    with session_scope(db) as session:
        from app.db.models import Opportunity

        opps = session.query(Opportunity).all()
        adapters = {o.source_adapter for o in opps}
        assert "jev_social" in adapters
        ig = [o for o in opps if o.source_adapter == "jev_social"]
        assert ig
        assert all(o.platform == "instagram" for o in ig)
    del discovery
    reset_engine()
