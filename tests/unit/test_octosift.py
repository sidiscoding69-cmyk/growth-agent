"""OctoSift adapter, AGPL pin, and Reddit live gate."""

from __future__ import annotations

import json

import pytest

from app.adapters.octosift import (
    LICENSE_ID,
    PINNED_COMMIT,
    OctoSiftAdapter,
    parse_scan_report,
    promotion_for_subreddit,
)
from app.config.loader import load_app_config
from app.config.schema import OctoSiftConfig
from app.paths import integrations_dir, project_root


def test_parse_scan_fixture() -> None:
    path = project_root() / "tests" / "fixtures" / "octosift_scan.json"
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    normalized = parse_scan_report(payload)
    assert normalized["status"] == "ok"
    assert len(normalized["items"]) == 3
    assert all(i["platform"] == "reddit" for i in normalized["items"])
    assert all(i["source_adapter"] == "octosift" for i in normalized["items"])
    ask = next(i for i in normalized["items"] if "AskHistorians" in (i.get("community_name") or ""))
    assert ask["promotion_allowed"] == "prohibited"


def test_promotion_helpers() -> None:
    assert promotion_for_subreddit("AskHistorians") == "prohibited"
    assert promotion_for_subreddit("anime") == "unknown"


def test_dry_run_adapter() -> None:
    result = OctoSiftAdapter().discover(dry_run=True)
    assert result.status == "dry_run"
    assert len(result.items) >= 1
    assert result.metadata and result.metadata["license"] == LICENSE_ID


def test_live_gate_blocked_by_default() -> None:
    result = OctoSiftAdapter().discover(dry_run=False)
    assert result.status == "blocked"
    assert any("permission" in e.lower() or "blocked" in e.lower() for e in result.errors)
    assert result.metadata and result.metadata.get("gate_open") is False


def test_config_rejects_live_without_approval() -> None:
    with pytest.raises(ValueError, match="live_access_approval_recorded"):
        OctoSiftConfig(live_collection_enabled=True, live_access_approval_recorded=False)


def test_pin_checkout_and_agpl() -> None:
    repo = integrations_dir() / "octosift" / "repo"
    assert repo.exists()
    license_text = (repo / "LICENSE").read_text(encoding="utf-8")
    assert "GNU AFFERO" in license_text.upper() or "AGPL" in license_text.upper()
    meta = json.loads((repo / "package.json").read_text(encoding="utf-8"))
    assert meta["license"] == "AGPL-3.0-only"
    notice = integrations_dir() / "octosift" / "AGPL_NOTICE.md"
    assert notice.exists()
    assert PINNED_COMMIT[:8] in notice.read_text(encoding="utf-8")


def test_shipped_config_live_gate_consistent() -> None:
    cfg = load_app_config()
    # Live Reddit requires all three flags; shipped config currently opens the gate
    # after operator commercial-use permission for live OctoSift testing.
    assert cfg.reddit.manual_url_intake_enabled is True
    assert cfg.integrations.octosift.live_collection_enabled is True
    assert cfg.integrations.octosift.live_access_approval_recorded is True
    assert cfg.reddit.live_collection_enabled is True
    assert len(cfg.reddit.approved_subreddits) >= 1
