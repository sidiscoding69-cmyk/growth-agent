"""Last30Days morning trend-brief adapter (pinned v4.9.0).

Runs the upstream Python engine as a separate process. Isolates inherited
cloud API keys so auto-reranking cannot make unbudgeted calls. Reddit is
excluded until the commercial access gate is resolved.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from app.adapters.base import AdapterResult, BaseAdapter
from app.paths import integrations_dir, project_root, raw_artifacts_dir

# Keys that can silently activate paid / remote reasoning in Last30Days.
CLOUD_KEY_ENV_VARS = (
    "OPENAI_API_KEY",
    "XAI_API_KEY",
    "OPENROUTER_API_KEY",
    "GOOGLE_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_GENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "LAST30DAYS_API_KEY",
    "LAST30DAYS_API_BASE",
    "PERPLEXITY_API_KEY",
    "SCRAPECREATORS_API_KEY",
)

DEFAULT_DISCOVER_QUERIES = (
    "anime theories and web-series debates",
    "history mysteries and competing interpretations",
    "philosophy psychology and human behaviour discussions",
    "gaming lore books and internet culture",
)


@dataclass(frozen=True)
class Last30DaysPaths:
    repo: Path
    script: Path

    @classmethod
    def default(cls) -> Last30DaysPaths:
        repo = integrations_dir() / "last30days" / "repo"
        script = repo / "skills" / "last30days" / "scripts" / "last30days.py"
        return cls(repo=repo, script=script)


def isolated_env(
    *,
    extra: dict[str, str] | None = None,
    exclude_reddit: bool = True,
    force_local_reasoning: bool = True,
) -> dict[str, str]:
    """Child-process environment: strip cloud keys; force local reasoning."""
    env = {k: v for k, v in os.environ.items() if k not in CLOUD_KEY_ENV_VARS}
    # Also clear empty placeholders that some shells leave
    for key in CLOUD_KEY_ENV_VARS:
        env.pop(key, None)
    if force_local_reasoning:
        env["LAST30DAYS_REASONING_PROVIDER"] = "local"
    if exclude_reddit:
        existing = env.get("EXCLUDE_SOURCES", "")
        parts = [p.strip() for p in existing.split(",") if p.strip()]
        if "reddit" not in parts:
            parts.append("reddit")
        env["EXCLUDE_SOURCES"] = ",".join(parts)
    # Never publish library or enable hosted backend via leftover vars
    env.pop("LAST30DAYS_API_KEY", None)
    env.pop("LAST30DAYS_API_BASE", None)
    if extra:
        env.update(extra)
    return env


def parse_discovery_json(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate versioned discovery contract and return a normalized brief dict."""
    kind = payload.get("kind")
    schema = str(payload.get("schema_version") or "")
    if kind != "discovery":
        raise ValueError(f"Expected discovery JSON kind, got {kind!r}")
    if not schema.startswith("1."):
        raise ValueError(f"Unsupported discovery schema_version: {schema!r}")

    topics: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    for row in payload.get("results") or []:
        urls = [u for u in (row.get("evidence_urls") or []) if isinstance(u, str)]
        # Drop reddit URLs from stored evidence while gate is closed
        safe_urls = [u for u in urls if "reddit.com" not in u.lower()]
        topic = {
            "rank": row.get("rank"),
            "topic": row.get("topic"),
            "why_spiking": row.get("why_spiking"),
            "momentum": row.get("momentum"),
            "velocity_score": row.get("velocity_score"),
            "sources": row.get("sources") or [],
            "evidence_urls": safe_urls,
            "command": row.get("command"),
        }
        topics.append(topic)
        for url in safe_urls[:3]:
            evidence.append(
                {
                    "topic": row.get("topic"),
                    "url": url,
                    "why": row.get("why_spiking"),
                    "date": payload.get("generated_at"),
                }
            )
    return {
        "schema_version": schema,
        "kind": kind,
        "domain": payload.get("domain"),
        "generated_at": payload.get("generated_at"),
        "window_days": payload.get("window_days"),
        "outcome": payload.get("outcome"),
        "source_status": payload.get("source_status") or {},
        "warnings": list(payload.get("warnings") or []),
        "topics": topics,
        "evidence": evidence,
        "raw_result_count": len(payload.get("results") or []),
    }


class Last30DaysAdapter(BaseAdapter):
    name = "last30days"

    def __init__(
        self,
        *,
        paths: Last30DaysPaths | None = None,
        fixture_path: Path | None = None,
        python_executable: str | None = None,
        exclude_reddit: bool = True,
        use_paid_reranking: bool = False,
    ) -> None:
        self.paths = paths or Last30DaysPaths.default()
        self.fixture_path = fixture_path or (
            project_root() / "tests" / "fixtures" / "last30days_discovery.json"
        )
        self.python_executable = python_executable or sys.executable
        self.exclude_reddit = exclude_reddit
        self.use_paid_reranking = use_paid_reranking

    def prompt_capabilities(self) -> dict[str, Any]:
        return {
            "configurable_system_prompt": False,
            "editable_research_question": True,
            "editable_topic_scope": True,
            "editable_time_window": True,
            "notes": "Pass topic/discover query and --days via our Discovery Instructions; engine system prompt is upstream-owned.",
        }

    def _ready(self) -> tuple[bool, str]:
        if not self.paths.script.exists():
            return False, f"Last30Days script missing at {self.paths.script}"
        return True, "ok"

    def preflight(self) -> AdapterResult:
        ready, msg = self._ready()
        if not ready:
            return AdapterResult(self.name, "needs_setup", errors=[msg])
        return self._run_cli(
            ["--preflight", "--emit=json"],
            purpose="preflight",
            timeout=60,
        )

    def discover(
        self,
        *,
        dry_run: bool = True,
        deadline_seconds: float | None = None,
        query: str | None = None,
    ) -> AdapterResult:
        del deadline_seconds
        if dry_run:
            return self._discover_from_fixture(query=query)

        ready, msg = self._ready()
        if not ready:
            return AdapterResult(self.name, "needs_setup", errors=[msg])

        discover_query = query or DEFAULT_DISCOVER_QUERIES[0]
        args = [
            "--discover",
            discover_query,
            "--emit=json",
            "--json-profile=agent",
            "--quick",
            "--no-browser-cookies",
        ]
        # Pin safer keyless sources; Reddit excluded via EXCLUDE_SOURCES too.
        args.extend(["--search", "hn"])
        return self._run_cli(args, purpose="discover", timeout=300, query=discover_query)

    def _discover_from_fixture(self, *, query: str | None) -> AdapterResult:
        if not self.fixture_path.exists():
            return AdapterResult(
                self.name,
                "error",
                errors=[f"Missing Last30Days fixture: {self.fixture_path}"],
            )
        payload = json.loads(self.fixture_path.read_text(encoding="utf-8-sig"))
        brief = parse_discovery_json(payload)
        artifact = raw_artifacts_dir() / "last30days_dry_run_discovery.json"
        artifact.write_text(json.dumps(brief, indent=2), encoding="utf-8")
        return AdapterResult(
            self.name,
            "dry_run",
            items=self._brief_to_seed_items(brief),
            warnings=[
                "DRY-RUN: Last30Days discovery fixture (mock engine output).",
                "Reddit evidence URLs stripped while reddit gate is closed.",
                *(brief.get("warnings") or []),
            ],
            artifact_path=str(artifact),
            metadata={
                "brief": brief,
                "query": query or "fixture",
                "pin": "v4.9.0",
                "windows_native_engine": True,
            },
        )

    def _run_cli(
        self,
        args: list[str],
        *,
        purpose: str,
        timeout: int,
        query: str | None = None,
    ) -> AdapterResult:
        # Product default: never allow unbudgeted cloud rerank via inherited keys.
        if self.use_paid_reranking:
            return AdapterResult(
                self.name,
                "error",
                errors=[
                    "Paid Last30Days reranking is not enabled in Growth Agent v1. "
                    "Set use_paid_reranking=false and use LAST30DAYS_REASONING_PROVIDER=local."
                ],
            )
        env = isolated_env(
            exclude_reddit=self.exclude_reddit,
            force_local_reasoning=True,
        )

        argv = [self.python_executable, str(self.paths.script), *args]
        try:
            completed = subprocess.run(
                argv,
                cwd=str(self.paths.repo),
                capture_output=True,
                text=True,
                timeout=timeout,
                shell=False,
                check=False,
                env=env,
            )
        except subprocess.TimeoutExpired:
            return AdapterResult(
                self.name,
                "error",
                errors=[f"Last30Days {purpose} timed out after {timeout}s"],
            )
        except Exception as exc:  # noqa: BLE001
            return AdapterResult(self.name, "error", errors=[str(exc)])

        stdout = (completed.stdout or "").strip()
        stderr = (completed.stderr or "").strip()
        if completed.returncode != 0:
            return AdapterResult(
                self.name,
                "error",
                errors=[
                    f"Last30Days {purpose} exited {completed.returncode}: "
                    f"{(stderr or stdout)[:800]}"
                ],
                metadata={"stderr_tail": stderr[-500:]},
            )

        try:
            # Engine may print notices before JSON; take last JSON object
            payload = self._extract_json(stdout)
        except (json.JSONDecodeError, ValueError) as exc:
            return AdapterResult(
                self.name,
                "error",
                errors=[f"Could not parse Last30Days JSON: {exc}"],
                metadata={"stdout_tail": stdout[-500:]},
            )

        if purpose == "preflight":
            artifact = raw_artifacts_dir() / "last30days_preflight.json"
            artifact.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            return AdapterResult(
                self.name,
                "ok",
                warnings=["Preflight completed; no research performed"],
                artifact_path=str(artifact),
                metadata={"preflight": payload, "isolated_cloud_keys": True},
            )

        brief = parse_discovery_json(payload)
        stamp = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y%m%d-%H%M%S")
        artifact = raw_artifacts_dir() / f"last30days_discovery_{stamp}.json"
        artifact.write_text(json.dumps({"query": query, "brief": brief, "raw": payload}, indent=2), encoding="utf-8")
        return AdapterResult(
            self.name,
            "ok",
            items=self._brief_to_seed_items(brief),
            warnings=list(brief.get("warnings") or []),
            artifact_path=str(artifact),
            metadata={
                "brief": brief,
                "query": query,
                "isolated_cloud_keys": True,
                "reasoning_provider": "local",
                "exclude_reddit": self.exclude_reddit,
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

    @staticmethod
    def _brief_to_seed_items(brief: dict[str, Any]) -> list[dict[str, Any]]:
        """Optional seed opportunities from non-reddit evidence URLs (for discovery merge)."""
        items: list[dict[str, Any]] = []
        for ev in brief.get("evidence") or []:
            url = ev.get("url")
            if not url:
                continue
            platform = "hacker_news" if "ycombinator" in url or "news.ycombinator" in url else "other"
            items.append(
                {
                    "platform": platform,
                    "source_adapter": "last30days",
                    "source_external_id": None,
                    "source_url": url,
                    "author_display_name": None,
                    "community_name": None,
                    "title": ev.get("topic"),
                    "content_excerpt": ev.get("why"),
                    "campaign_id": None,
                    "evidence": [ev],
                    "source_metadata": {"from_trend_brief": True},
                    "promotion_allowed": "unknown",
                    "recommended_action": "monitor",
                }
            )
        return items[:8]
