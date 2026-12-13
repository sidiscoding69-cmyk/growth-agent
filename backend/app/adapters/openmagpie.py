"""OpenMagpie one-pass adapter.

Pinned release lives under integrations/openmagpie/repo.
We never start `make up-jobs`. On Windows we invoke the same Docker manage.py
commands that `make local-tick` wraps, without requiring GNU make.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.adapters.base import AdapterResult, BaseAdapter
from app.paths import integrations_dir, project_root, raw_artifacts_dir

# Source kinds we allow from OpenMagpie for Oldo v1.
APPROVED_SOURCE_KINDS = {"hn_feed", "hn_comment", "rss"}
BLOCKED_SOURCE_KINDS = {
    "reddit_subreddit",
    "twitter_search",
    "youtube_search",
    "producthunt_launches",
}

# Exact manage.py commands that compose `make local-tick` (from make/local.mk).
LOCAL_TICK_COMMANDS = (
    "poll_due_feeds",
    "process_due_watches",
    "process_due_backfills",
    "process_due_runs",
    "process_due_digests",
    "send_outbound_emails",
    "emit_telemetry_heartbeat",
)


KIND_TO_PLATFORM = {
    "hn_feed": "hacker_news",
    "hn_comment": "hacker_news",
    "rss": "rss",
    "reddit_subreddit": "reddit",
    "twitter_search": "other",
    "youtube_search": "youtube",
    "producthunt_launches": "product_hunt",
}


def parse_webhook_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize OpenMagpie webhook/log delivery JSON into raw opportunity dicts."""
    items_out: list[dict[str, Any]] = []
    for entry in payload.get("items") or []:
        source = entry.get("source") or {}
        kind = str(source.get("kind") or "")
        if kind in BLOCKED_SOURCE_KINDS:
            continue
        if kind and kind not in APPROVED_SOURCE_KINDS:
            continue
        item = entry.get("item") or {}
        url = item.get("url")
        if not url:
            continue
        external = str(entry.get("key") or "")
        items_out.append(
            {
                "platform": KIND_TO_PLATFORM.get(kind, "other"),
                "source_adapter": "openmagpie",
                "source_external_id": external or None,
                "source_url": url,
                "author_display_name": None,
                "community_name": source.get("label"),
                "title": item.get("title"),
                "content_excerpt": (item.get("body") or item.get("text") or "")[:2000],
                "campaign_id": None,
                "evidence": [{"url": url, "excerpt": (item.get("title") or "")[:240]}],
                "source_metadata": {
                    "openmagpie_key": external,
                    "source_kind": kind,
                    "watch": payload.get("watch"),
                    "delivery": payload.get("delivery"),
                },
                "promotion_allowed": "unknown",
                "recommended_action": "comment",
            }
        )
    return items_out


class OpenMagpieAdapter(BaseAdapter):
    name = "openmagpie"

    def __init__(
        self,
        *,
        repo_path: Path | None = None,
        fixture_path: Path | None = None,
    ) -> None:
        self.repo_path = repo_path or (integrations_dir() / "openmagpie" / "repo")
        self.fixture_path = fixture_path or (
            project_root() / "tests" / "fixtures" / "openmagpie_webhook.json"
        )

    def prompt_capabilities(self) -> dict[str, Any]:
        return {
            "configurable_system_prompt": False,
            "natural_language_watch_criteria": True,
            "notes": (
                "Expose watch/feed criteria via our Discovery Instructions UI; "
                "do not claim Magpie accepted an unsupported internal system prompt."
            ),
        }

    def _repo_ready(self) -> tuple[bool, str]:
        if not self.repo_path.exists():
            return False, f"OpenMagpie not cloned at {self.repo_path}"
        if not (self.repo_path / "make" / "local.mk").exists():
            return False, "OpenMagpie checkout missing make/local.mk"
        return True, "ok"

    def _docker_available(self) -> bool:
        return shutil.which("docker") is not None

    def _stack_running(self) -> bool:
        if not self._docker_available():
            return False
        try:
            completed = subprocess.run(
                ["docker", "compose", "ps", "--status", "running", "-q", "core"],
                cwd=str(self.repo_path),
                capture_output=True,
                text=True,
                timeout=20,
                shell=False,
                check=False,
            )
        except Exception:  # noqa: BLE001
            return False
        return completed.returncode == 0 and bool(completed.stdout.strip())

    def run_local_tick(self) -> AdapterResult:
        """Equivalent of `make local-tick` without GNU make; never starts up-jobs."""
        ready, msg = self._repo_ready()
        if not ready:
            return AdapterResult(self.name, "needs_setup", errors=[msg])
        if not self._docker_available():
            return AdapterResult(
                self.name,
                "needs_setup",
                errors=["Docker not found; OpenMagpie local-tick requires Docker Compose"],
            )
        if not self._stack_running():
            return AdapterResult(
                self.name,
                "needs_setup",
                errors=[
                    "OpenMagpie Docker `core` service is not running. "
                    "From integrations/openmagpie/repo run: docker compose up -d "
                    "(after quickstart). Do NOT run make up-jobs."
                ],
            )

        logs: list[str] = []
        for cmd in LOCAL_TICK_COMMANDS:
            argv = [
                "docker",
                "compose",
                "exec",
                "-T",
                "core",
                "uv",
                "run",
                "--package",
                "openmagpie-core",
                "python",
                "apps/core/manage.py",
                cmd,
            ]
            try:
                completed = subprocess.run(
                    argv,
                    cwd=str(self.repo_path),
                    capture_output=True,
                    text=True,
                    timeout=120,
                    shell=False,
                    check=False,
                )
            except Exception as exc:  # noqa: BLE001
                return AdapterResult(
                    self.name,
                    "error",
                    errors=[f"local-tick step {cmd} failed to start: {exc}"],
                    metadata={"logs": logs},
                )
            logs.append(f"$ {' '.join(argv)}\nrc={completed.returncode}")
            if completed.returncode != 0:
                return AdapterResult(
                    self.name,
                    "error",
                    errors=[
                        f"local-tick step {cmd} exited {completed.returncode}: "
                        f"{(completed.stderr or completed.stdout)[:500]}"
                    ],
                    metadata={"logs": logs},
                )
        return AdapterResult(
            self.name,
            "ok",
            warnings=[
                "One-pass local-tick completed via docker compose exec. "
                "Parse delivered webhook/log artifacts separately; up-jobs was not started."
            ],
            metadata={"logs": logs, "commands": list(LOCAL_TICK_COMMANDS)},
        )

    def discover(self, *, dry_run: bool = True, deadline_seconds: float | None = None) -> AdapterResult:
        del deadline_seconds
        if dry_run:
            if not self.fixture_path.exists():
                return AdapterResult(
                    self.name,
                    "error",
                    errors=[f"Missing OpenMagpie fixture: {self.fixture_path}"],
                )
            payload = json.loads(self.fixture_path.read_text(encoding="utf-8"))
            items = parse_webhook_payload(payload)
            artifact = raw_artifacts_dir() / "openmagpie_dry_run_webhook.json"
            artifact.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            return AdapterResult(
                self.name,
                "dry_run",
                items=items,
                warnings=[
                    "DRY-RUN: OpenMagpie webhook fixture only. "
                    "Blocked kinds (reddit/x/youtube/product_hunt) are filtered out."
                ],
                artifact_path=str(artifact),
                metadata={"count": len(items), "pin": "v0.13.0"},
            )

        # Live path: attempt one-pass tick; item collection still needs webhook capture
        # configured by the operator. We do not invent scrapers.
        tick = self.run_local_tick()
        if tick.status != "ok":
            return tick
        return AdapterResult(
            self.name,
            "partial",
            items=[],
            warnings=tick.warnings
            + [
                "Live tick ran, but Growth Agent item ingest expects webhook/log delivery "
                "artifacts. Configure an OpenMagpie webhook to 127.0.0.1 or collect log JSON."
            ],
            metadata=tick.metadata,
        )
