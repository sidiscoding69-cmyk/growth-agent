"""OctoSift Reddit specialist adapter (Milestone 6).

Separate AGPL process only. Live scans require an explicit commercial-use
permission gate. Dry-run uses a ScanReport fixture. Never starts the worker.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.adapters.base import AdapterResult, BaseAdapter
from app.paths import integrations_dir, project_root, raw_artifacts_dir

PINNED_COMMIT = "dab83e3556344b6774454b06bb33584ceb3a3d88"
PINNED_VERSION = "0.1.0"
LICENSE_ID = "AGPL-3.0-only"

# Communities where promotion is typically prohibited — drafts must not mention Oldo.
PROHIBITED_SUBREDDITS = frozenset(
    {
        "askhistorians",
        "askscience",
        "askacademia",
        "changemyview",
    }
)


def promotion_for_subreddit(subreddit: str | None) -> str:
    name = (subreddit or "").strip().lstrip("r/").lower()
    if not name:
        return "unknown"
    if name in PROHIBITED_SUBREDDITS:
        return "prohibited"
    return "unknown"


def parse_scan_report(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize OctoSift ScanReport JSON into raw opportunity dicts + metadata."""
    status = str(payload.get("status") or "unknown")
    leads = list(payload.get("leads") or [])
    counts = dict(payload.get("counts") or {})
    items: list[dict[str, Any]] = []
    for lead in leads:
        if not isinstance(lead, dict):
            continue
        url = lead.get("url")
        if not url or "reddit.com" not in str(url).lower():
            continue
        subreddit = str(lead.get("subreddit") or "")
        community = f"r/{subreddit.lstrip('r/')}" if subreddit else None
        promo = promotion_for_subreddit(subreddit)
        items.append(
            {
                "platform": "reddit",
                "source_adapter": "octosift",
                "source_external_id": lead.get("id"),
                "source_url": url,
                "author_display_name": None,
                "community_name": community,
                "title": lead.get("title"),
                "content_excerpt": lead.get("reason"),
                "campaign_id": None,
                "evidence": [
                    {
                        "url": url,
                        "excerpt": lead.get("reason"),
                        "score": lead.get("score"),
                    }
                ],
                "source_metadata": {
                    "octosift_score": lead.get("score"),
                    "octosift_drafted": bool(lead.get("drafted")),
                    "product_name": lead.get("productName"),
                    "scan_status": status,
                },
                "promotion_allowed": promo,
                "recommended_action": "comment" if promo != "prohibited" else "monitor",
            }
        )
    return {
        "status": status,
        "run_id": payload.get("runId"),
        "counts": counts,
        "cost_usd": payload.get("costUsd"),
        "error": payload.get("error"),
        "blocked": bool(counts.get("blocked")),
        "items": items,
    }


class OctoSiftAdapter(BaseAdapter):
    name = "octosift"

    def __init__(
        self,
        *,
        repo_path: Path | None = None,
        fixture_path: Path | None = None,
        live_collection_enabled: bool = False,
        live_access_approval_recorded: bool = False,
        reddit_live_collection_enabled: bool = False,
        block_reason: str = (
            "Await Reddit commercial-use permission and verify collector access path."
        ),
        approved_subreddits: list[str] | None = None,
        pnpm_executable: str | None = None,
    ) -> None:
        self.repo_path = repo_path or (integrations_dir() / "octosift" / "repo")
        self.fixture_path = fixture_path or (
            project_root() / "tests" / "fixtures" / "octosift_scan.json"
        )
        self.live_collection_enabled = live_collection_enabled
        self.live_access_approval_recorded = live_access_approval_recorded
        self.reddit_live_collection_enabled = reddit_live_collection_enabled
        self.block_reason = block_reason
        from app.services.octosift_config import resolve_approved_subreddits

        self.approved_subreddits = resolve_approved_subreddits(approved_subreddits)
        self.pnpm_executable = pnpm_executable or (
            shutil.which("pnpm.cmd") or shutil.which("pnpm") or "pnpm"
        )

    def prompt_capabilities(self) -> dict[str, Any]:
        return {
            "configurable_system_prompt": False,
            "editable_subreddit_allowlist": True,
            "editable_product_profile": True,
            "notes": (
                "OctoSift owns its internal prompts. Configure product/subreddits in its "
                "dashboard; Growth Agent applies local qualification/drafting after parse."
            ),
        }

    def live_gate_open(self) -> bool:
        return bool(
            self.live_collection_enabled
            and self.live_access_approval_recorded
            and self.reddit_live_collection_enabled
        )

    def _checkout_ready(self) -> tuple[bool, str]:
        if not (self.repo_path / "package.json").exists():
            return False, f"OctoSift not cloned at {self.repo_path}"
        license_path = self.repo_path / "LICENSE"
        if license_path.exists():
            text = license_path.read_text(encoding="utf-8", errors="ignore")
            if "GNU AFFERO" not in text.upper() and "AGPL" not in text.upper():
                return False, "OctoSift LICENSE does not look like AGPL-3.0"
        return True, "ok"

    def discover(self, *, dry_run: bool = True, deadline_seconds: float | None = None) -> AdapterResult:
        del deadline_seconds
        if dry_run:
            return self._from_fixture()

        if not self.live_gate_open():
            missing = []
            if not self.reddit_live_collection_enabled:
                missing.append("reddit.live_collection_enabled")
            if not self.live_collection_enabled:
                missing.append("integrations.octosift.live_collection_enabled")
            if not self.live_access_approval_recorded:
                missing.append("integrations.octosift.live_access_approval_recorded")
            return AdapterResult(
                self.name,
                "blocked",
                errors=[
                    f"Live OctoSift Reddit scan blocked: {self.block_reason} "
                    f"Missing flags: {', '.join(missing)}. Use manual URL intake."
                ],
                metadata={
                    "gate_open": False,
                    "license": LICENSE_ID,
                    "pin": {"commit": PINNED_COMMIT, "version": PINNED_VERSION},
                },
            )

        ready, msg = self._checkout_ready()
        if not ready:
            return AdapterResult(self.name, "needs_setup", errors=[msg])

        return self._run_once_json()

    def _from_fixture(self) -> AdapterResult:
        if not self.fixture_path.exists():
            return AdapterResult(
                self.name,
                "error",
                errors=[f"Missing OctoSift fixture: {self.fixture_path}"],
            )
        payload = json.loads(self.fixture_path.read_text(encoding="utf-8-sig"))
        normalized = parse_scan_report(payload)
        items = self._filter_allowlist(normalized["items"])
        artifact = raw_artifacts_dir() / "octosift_dry_run_scan.json"
        artifact.write_text(
            json.dumps({"normalized": normalized, "pin": PINNED_COMMIT}, indent=2),
            encoding="utf-8",
        )
        return AdapterResult(
            self.name,
            "dry_run",
            items=items,
            warnings=[
                "DRY-RUN: OctoSift ScanReport fixture (no Reddit network).",
                "Live scan remains gated until commercial-use permission flags are set.",
                f"License pin: {LICENSE_ID}",
            ],
            artifact_path=str(artifact),
            metadata={
                "normalized": normalized,
                "license": LICENSE_ID,
                "pin": {"commit": PINNED_COMMIT, "version": PINNED_VERSION},
                "gate_open": False,
            },
        )

    def _filter_allowlist(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not self.approved_subreddits:
            return items
        out: list[dict[str, Any]] = []
        for item in items:
            community = str(item.get("community_name") or "").lstrip("r/").lower()
            if community in self.approved_subreddits:
                out.append(item)
        return out

    def _scan_env(self) -> dict[str, str]:
        """Prefer portable Node 22.14+ when system Node is too old for OctoSift."""
        import os

        env = {k: v for k, v in os.environ.items() if isinstance(v, str)}
        path_key = "Path" if os.name == "nt" and "Path" in env and "PATH" not in env else "PATH"
        current = env.get(path_key, "")
        prefixes: list[str] = []
        portable = project_root() / "tools" / "node-22.24.0"
        node_exe = portable / ("node.exe" if os.name == "nt" else "node")
        if node_exe.exists():
            prefixes.append(str(portable))
        if os.name == "nt":
            npm_global = Path.home() / "AppData" / "Roaming" / "npm"
            if npm_global.exists():
                prefixes.append(str(npm_global))
        for prefix in reversed(prefixes):
            if prefix.lower() not in current.lower():
                current = prefix + os.pathsep + current
        env[path_key] = current
        return env

    def _run_once_json(self) -> AdapterResult:
        # Explicit one-shot only — never start worker/dashboard as part of the batch.
        argv = [self.pnpm_executable, "scan", "--once", "--json"]
        try:
            completed = subprocess.run(
                argv,
                cwd=str(self.repo_path),
                capture_output=True,
                text=True,
                timeout=600,
                shell=False,
                check=False,
                env=self._scan_env(),
            )
        except FileNotFoundError:
            return AdapterResult(
                self.name,
                "needs_setup",
                errors=["pnpm not found. Install pnpm 9.x for OctoSift one-shot scans."],
            )
        except subprocess.TimeoutExpired:
            return AdapterResult(
                self.name,
                "error",
                errors=["OctoSift scan --once timed out after 600s"],
            )

        stdout = (completed.stdout or "").strip()
        stderr = (completed.stderr or "").strip()
        if completed.returncode != 0 and not stdout:
            return AdapterResult(
                self.name,
                "error",
                errors=[f"OctoSift exited {completed.returncode}: {(stderr or stdout)[:800]}"],
            )

        try:
            payload = self._extract_json(stdout)
        except (json.JSONDecodeError, ValueError) as exc:
            return AdapterResult(
                self.name,
                "error",
                errors=[f"Could not parse OctoSift JSON: {exc}"],
                metadata={"stderr_tail": stderr[-400:]},
            )

        normalized = parse_scan_report(payload)
        items = self._filter_allowlist(normalized["items"])
        artifact = raw_artifacts_dir() / "octosift_live_scan.json"
        artifact.write_text(
            json.dumps({"normalized": normalized, "raw": payload}, indent=2),
            encoding="utf-8",
        )
        status = "ok" if normalized["status"] in {"ok", "partial"} else "partial"
        if normalized.get("blocked"):
            status = "partial"
        return AdapterResult(
            self.name,
            status,
            items=items,
            warnings=[normalized["error"]] if normalized.get("error") else [],
            artifact_path=str(artifact),
            metadata={
                "normalized": normalized,
                "license": LICENSE_ID,
                "pin": {"commit": PINNED_COMMIT, "version": PINNED_VERSION},
                "gate_open": True,
                "one_shot_only": True,
            },
        )

    @staticmethod
    def _extract_json(stdout: str) -> dict[str, Any]:
        text = stdout.strip()
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("No JSON object in stdout")
        data = json.loads(text[start : end + 1])
        if not isinstance(data, dict):
            raise ValueError("JSON root was not an object")
        return data
