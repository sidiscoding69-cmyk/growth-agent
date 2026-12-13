"""Dry-run discovery adapter — loads labelled fixtures only."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.adapters.base import AdapterResult, BaseAdapter
from app.paths import project_root


class FixtureDiscoveryAdapter(BaseAdapter):
    name = "fixture"

    def __init__(self, fixture_path: Path | None = None) -> None:
        self.fixture_path = fixture_path or (
            project_root() / "tests" / "fixtures" / "discovery_batch.json"
        )

    def discover(self, *, dry_run: bool = True, deadline_seconds: float | None = None) -> AdapterResult:
        del deadline_seconds
        if not dry_run:
            return AdapterResult(
                adapter_name=self.name,
                status="error",
                errors=["Fixture adapter cannot run in --live mode"],
            )
        if not self.fixture_path.exists():
            return AdapterResult(
                adapter_name=self.name,
                status="error",
                errors=[f"Missing fixture file: {self.fixture_path}"],
            )
        raw: list[dict[str, Any]] = json.loads(self.fixture_path.read_text(encoding="utf-8"))
        return AdapterResult(
            adapter_name=self.name,
            status="dry_run",
            items=raw,
            warnings=["DRY-RUN: results loaded from fixtures, not live sources"],
            artifact_path=str(self.fixture_path),
            metadata={"count": len(raw)},
        )

    def prompt_capabilities(self) -> dict[str, Any]:
        return {
            "configurable_system_prompt": False,
            "notes": "Fixture adapter; Prompt Studio controls apply in central scoring/drafting",
        }
