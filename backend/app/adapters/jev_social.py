"""SocAI + Jev Social — bounded, read-only Instagram research (Milestone 5).

Runs on the Windows host (Chrome + socai CLI). Never posts or comments.
Decision path: local Kev (loopback System One) first; budgeted OpenRouter
Gemini fallback only when Kev fails benchmark and shared cloud budget allows.
Report synthesis is always off (deterministic evidence report).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.request import urlopen
from zoneinfo import ZoneInfo

from app.adapters.base import AdapterResult, BaseAdapter
from app.paths import integrations_dir, project_root, raw_artifacts_dir

# Instagram-only for Oldo v1. TikTok/LinkedIn stay off the allowlist.
ALLOWED_PLATFORMS = frozenset({"instagram"})

# Operation kinds we accept when normalizing Jev action history.
READ_ONLY_ACTION_KINDS = frozenset(
    {
        "search",
        "read_post",
        "read_profile",
        "profile",
        "page_state",
        "finish",
    }
)

# Explicit write / engagement surface — must never appear as allowed tools.
FORBIDDEN_ACTION_KINDS = frozenset(
    {
        "comment",
        "post",
        "like",
        "follow",
        "message",
        "dm",
        "share",
        "publish",
        "reply",
        "download_media",
    }
)

# Match write/engagement intents only. Negation ("do not comment") and read
# intents ("read comments") must remain allowed.
FORBIDDEN_GOAL_PATTERNS = (
    re.compile(
        r"(?<!\bdo not )(?<!\bdon't )(?<!\bdont )"
        r"\b((leave|write|submit|post|publish)\s+(a\s+)?comment|comment\s+on)\b",
        re.I,
    ),
    re.compile(
        r"(?<!\bdo not )(?<!\bdon't )(?<!\bdont )"
        r"\b(like|follow|dm|message)\s+(the\s+)?(account|post|profile|creator|page)\b",
        re.I,
    ),
    re.compile(r"\bauto[- ]?post\b", re.I),
    re.compile(r"\b(promote|spam)\b.{0,40}\b(comment|post|reply)\b", re.I),
)

SENSITIVE_KEY_SUFFIXES = ("path", "dir", "command", "env", "token", "key", "secret", "cookie", "cookies", "dom")

DEFAULT_GOAL = (
    "Find niche Instagram accounts and posts about anime theories, history mysteries, "
    "philosophy psychology, or gaming lore. Prefer discussion-oriented posts; open one "
    "relevant post and read visible comments. Do not post, comment, like, or follow."
)

PINNED_JEV_RELEASE = "v0.1.13"
PINNED_JEV_COMMIT = "2058ea22ad5d6586e1339029bc0cc2715637e0b9"
PINNED_SOCAI_RELEASE = "v0.6.18"


@dataclass(frozen=True)
class JevPaths:
    root: Path
    package_json: Path
    bin_js: Path

    @classmethod
    def default(cls) -> JevPaths:
        root = integrations_dir() / "socai-jev" / "repo"
        return cls(
            root=root,
            package_json=root / "package.json",
            bin_js=root / "bin" / "jev-social.js",
        )


@dataclass(frozen=True)
class DecisionProviderChoice:
    provider: str  # local_kev | openrouter | none
    reason: str
    env_updates: dict[str, str]
    inject_openrouter_key: bool = False


def goal_is_safe(goal: str) -> tuple[bool, str]:
    text = (goal or "").strip()
    if not text:
        return False, "Research goal is empty"
    for pattern in FORBIDDEN_GOAL_PATTERNS:
        if pattern.search(text):
            return False, f"Goal requests a write/engagement action (matched {pattern.pattern!r})"
    return True, "ok"


def strip_sensitive_fields(value: Any) -> Any:
    """Drop keys that may contain secrets, paths, or raw CLI internals."""
    if isinstance(value, list):
        return [strip_sensitive_fields(v) for v in value]
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            key = str(k)
            lower = key.lower()
            if lower.endswith(SENSITIVE_KEY_SUFFIXES) or lower in {
                "cookies",
                "stdout",
                "stderr",
                "local_path",
                "run_dir",
            }:
                continue
            out[key] = strip_sensitive_fields(v)
        return out
    return value


def _instagram_url(url: str | None) -> bool:
    if not url or not isinstance(url, str):
        return False
    lower = url.lower()
    return lower.startswith("https://") and (
        "instagram.com/" in lower or "instagr.am/" in lower
    )


def parse_jev_run(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize a Jev Social stdout run object into opportunities + metadata."""
    status = str(payload.get("status") or "unknown")
    stop_reason = str(payload.get("stopReason") or payload.get("stop_reason") or "")
    result = payload.get("result") or {}
    raw_items = list(result.get("items") or payload.get("items") or [])
    actions = list(payload.get("actions") or [])

    forbidden_seen: list[str] = []
    for action in actions:
        block = action.get("action") if isinstance(action.get("action"), dict) else action
        kind = str((block or {}).get("kind") or "") if isinstance(block, dict) else ""
        kind_l = kind.lower().strip()
        if not kind_l:
            continue
        if kind_l in READ_ONLY_ACTION_KINDS or kind_l.startswith("read_"):
            continue
        if kind_l in FORBIDDEN_ACTION_KINDS or any(
            token in kind_l for token in ("comment", "post", "like", "follow", "message", "publish")
        ):
            forbidden_seen.append(kind_l)

    opportunities: list[dict[str, Any]] = []
    evidence_ledger: list[dict[str, Any]] = []
    for row in raw_items:
        if not isinstance(row, dict):
            continue
        url = row.get("url") or row.get("source_url")
        if not _instagram_url(url):
            continue
        caption = (
            row.get("caption")
            or row.get("title")
            or row.get("text")
            or ""
        )
        author = row.get("author") or row.get("username") or row.get("name")
        comments = row.get("top_comments") or row.get("comments") or []
        comment_excerpts: list[str] = []
        for c in comments[:5]:
            if isinstance(c, dict) and c.get("text"):
                comment_excerpts.append(str(c["text"])[:400]
                )
            elif isinstance(c, str):
                comment_excerpts.append(c[:400])
        detail_read = bool(row.get("detail_read"))
        evidence = {
            "url": url,
            "caption_excerpt": str(caption)[:500],
            "author": author,
            "detail_read": detail_read,
            "comment_excerpts": comment_excerpts,
            "observed_date": row.get("date") or row.get("observed_at"),
            "engagement": {
                k: row.get(k)
                for k in ("likes", "like_count", "comments_count", "comment_count", "views")
                if row.get(k) is not None
            },
        }
        evidence_ledger.append(evidence)
        opportunities.append(
            {
                "platform": "instagram",
                "source_adapter": "jev_social",
                "source_external_id": None,
                "source_url": url,
                "author_display_name": author,
                "community_name": None,
                "title": (str(caption)[:120] if caption else f"Instagram @{author or 'post'}"),
                "content_excerpt": str(caption)[:2000],
                "campaign_id": None,
                "evidence": [evidence],
                "source_metadata": {
                    "detail_read": detail_read,
                    "comment_excerpts": comment_excerpts,
                    "jev_status": status,
                    "stop_reason": stop_reason[:500],
                },
                "promotion_allowed": "unknown",
                "recommended_action": "comment" if detail_read else "monitor",
            }
        )

    operation_history: list[dict[str, Any]] = []
    for action in actions:
        block = action.get("action") if isinstance(action.get("action"), dict) else action
        if not isinstance(block, dict):
            continue
        operation_history.append(
            {
                "kind": block.get("kind"),
                "target": block.get("target"),
                "status": action.get("status") or block.get("status"),
                "confidence": action.get("confidence") or block.get("confidence"),
                "elapsed_ms": action.get("elapsedMs") or action.get("elapsed_ms"),
                "summary": action.get("summary") or block.get("summary"),
            }
        )

    gate = status in {"blocked", "login_required"} or any(
        token in stop_reason.lower()
        for token in ("login", "captcha", "challenge", "access", "rate limit", "verification")
    )

    return {
        "status": status,
        "stop_reason": stop_reason,
        "gate": gate,
        "items": opportunities,
        "evidence": evidence_ledger,
        "operation_history": operation_history,
        "forbidden_actions_seen": forbidden_seen,
        "timings": {
            "elapsed_ms": payload.get("elapsedMs"),
            "jev_elapsed_ms": payload.get("jevElapsedMs"),
            "socai_elapsed_ms": payload.get("socaiElapsedMs"),
        },
        "report_excerpt": _report_excerpt(payload.get("report")),
    }


def _report_excerpt(report: Any) -> str | None:
    if report is None:
        return None
    if isinstance(report, str):
        return report[:2000]
    if isinstance(report, dict):
        markdown = report.get("markdown") or report.get("text")
        if isinstance(markdown, str):
            return markdown[:2000]
    return None


def probe_kev(
    *,
    url: str = "http://127.0.0.1:8009/v1/systemone",
    timeout_s: float = 3.0,
) -> dict[str, Any]:
    """Lightweight reachability probe for the documented local Kev endpoint."""
    if not url.startswith("http://"):
        return {"ok": False, "reason": "Kev URL must be plain HTTP loopback"}
    host = url.split("://", 1)[1].split("/", 1)[0].lower()
    if host not in {"127.0.0.1:8009", "localhost:8009", "[::1]:8009", "127.0.0.1", "localhost"}:
        # Allow only loopback hosts; port may vary slightly in tests.
        hostname = host.rsplit(":", 1)[0].strip("[]")
        if hostname not in {"127.0.0.1", "localhost", "::1"}:
            return {"ok": False, "reason": f"Non-loopback Kev URL rejected: {host}"}
    if "/v1/systemone" not in url:
        return {"ok": False, "reason": "Kev URL must end with /v1/systemone"}
    try:
        # GET may 404/405; connection success is enough for "reachable".
        with urlopen(url, timeout=timeout_s) as resp:  # noqa: S310 — loopback only
            code = getattr(resp, "status", 200)
        return {"ok": True, "http_status": code, "url": url}
    except URLError as exc:
        reason = str(exc.reason if hasattr(exc, "reason") else exc)
        # Connection refused => not running
        return {"ok": False, "reason": reason, "url": url}
    except Exception as exc:  # noqa: BLE001
        # Some servers reject GET with HTTPError — still means reachable.
        name = type(exc).__name__
        if "HTTPError" in name:
            return {"ok": True, "http_status": getattr(exc, "code", None), "url": url}
        return {"ok": False, "reason": str(exc), "url": url}


def choose_decision_provider(
    *,
    local_kev_enabled: bool,
    openrouter_enabled: bool,
    openrouter_key_present: bool,
    preferred: str = "local_kev",
    kev_url: str = "http://127.0.0.1:8009/v1/systemone",
    kev_model: str = "kev-latest",
    kev_timeout_ms: int = 120_000,
    kev_probe: dict[str, Any] | None = None,
) -> DecisionProviderChoice:
    """Prefer local Kev; fall back to OpenRouter only when enabled + key + budget path."""
    probe = kev_probe if kev_probe is not None else (
        probe_kev(url=kev_url) if local_kev_enabled else {"ok": False, "reason": "local_kev_disabled"}
    )
    if preferred == "local_kev" and local_kev_enabled and probe.get("ok"):
        return DecisionProviderChoice(
            provider="local_kev",
            reason="Local Kev System One reachable on loopback",
            env_updates={
                "JEV_SOCIAL_SYSTEM_ONE_URL": kev_url,
                "JEV_SOCIAL_SYSTEM_ONE_MODEL": kev_model,
                "JEV_SOCIAL_SYSTEM_ONE_TIMEOUT_MS": str(kev_timeout_ms),
                "OPENROUTER_REPORT_MODEL": "off",
            },
            inject_openrouter_key=False,
        )
    if openrouter_enabled and openrouter_key_present:
        reason = "Local Kev unavailable; using budgeted OpenRouter Gemini decisions"
        if not local_kev_enabled:
            reason = "local_kev_enabled=false; using budgeted OpenRouter Gemini decisions"
        elif probe.get("reason"):
            reason = f"Kev probe failed ({probe.get('reason')}); using budgeted OpenRouter"
        return DecisionProviderChoice(
            provider="openrouter",
            reason=reason,
            env_updates={"OPENROUTER_REPORT_MODEL": "off"},
            inject_openrouter_key=True,
        )
    return DecisionProviderChoice(
        provider="none",
        reason=(
            "No decision provider: start local Kev on :8009 or configure OPENROUTER_API_KEY "
            "under shared ModelBudgetManager caps"
        ),
        env_updates={"OPENROUTER_REPORT_MODEL": "off"},
        inject_openrouter_key=False,
    )


def build_child_env(
    *,
    choice: DecisionProviderChoice,
    openrouter_api_key: str | None = None,
    extra: dict[str, str] | None = None,
) -> dict[str, str]:
    """Child env: telemetry off, report synthesis off, no accidental key leak to Kev."""
    env = {k: v for k, v in os.environ.items()}
    # Never forward OpenRouter to the child unless this path explicitly injects it.
    env.pop("OPENROUTER_API_KEY", None)
    env["SOCAI_TELEMETRY"] = "0"
    env["OPENROUTER_REPORT_MODEL"] = "off"
    env.update(choice.env_updates)
    if choice.inject_openrouter_key and openrouter_api_key:
        env["OPENROUTER_API_KEY"] = openrouter_api_key
    if extra:
        env.update(extra)
    return env


class JevSocialAdapter(BaseAdapter):
    name = "jev_social"

    def __init__(
        self,
        *,
        paths: JevPaths | None = None,
        fixture_path: Path | None = None,
        max_steps: int = 8,
        result_limit: int = 4,
        local_kev_enabled: bool = True,
        openrouter_enabled: bool = True,
        preferred_decision_provider: str = "local_kev",
        kev_url: str = "http://127.0.0.1:8009/v1/systemone",
        kev_model: str = "kev-latest",
        openrouter_api_key: str | None = None,
        in_docker: bool = False,
        node_executable: str | None = None,
    ) -> None:
        self.paths = paths or JevPaths.default()
        self.fixture_path = fixture_path or (
            project_root() / "tests" / "fixtures" / "jev_instagram_run.json"
        )
        self.max_steps = max(1, min(30, max_steps))
        self.result_limit = max(1, min(100, result_limit))
        self.local_kev_enabled = local_kev_enabled
        self.openrouter_enabled = openrouter_enabled
        self.preferred_decision_provider = preferred_decision_provider
        self.kev_url = kev_url
        self.kev_model = kev_model
        self.openrouter_api_key = openrouter_api_key
        self.in_docker = in_docker
        self.node_executable = node_executable or shutil.which("node") or "node"

    def prompt_capabilities(self) -> dict[str, Any]:
        return {
            "configurable_system_prompt": False,
            "editable_research_goal": True,
            "editable_target_accounts": True,
            "editable_step_limit": True,
            "platforms": sorted(ALLOWED_PLATFORMS),
            "read_only": True,
            "forbidden_actions": sorted(FORBIDDEN_ACTION_KINDS),
            "notes": (
                "Jev chooses from typed read-only ops; socai executes in Chrome. "
                "Never expose comment/post/like/follow. Report synthesis forced off."
            ),
        }

    def _checkout_ready(self) -> tuple[bool, str]:
        if not self.paths.package_json.exists():
            return False, f"Jev Social checkout missing at {self.paths.root}"
        if not self.paths.bin_js.exists():
            return False, f"Jev Social bin missing at {self.paths.bin_js}"
        try:
            meta = json.loads(self.paths.package_json.read_text(encoding="utf-8"))
            version = str(meta.get("version") or "")
            if version and version != PINNED_JEV_RELEASE.lstrip("v"):
                return True, f"ok (version={version}; expected {PINNED_JEV_RELEASE})"
        except (json.JSONDecodeError, OSError):
            pass
        return True, "ok"

    def _socai_ready(self) -> tuple[bool, str]:
        socai = shutil.which("socai") or os.environ.get("SOCAI_BIN")
        if not socai:
            return False, "socai CLI not on PATH (install pinned v0.6.18 on the host)"
        return True, f"socai at {socai}"

    def discover(
        self,
        *,
        dry_run: bool = True,
        deadline_seconds: float | None = None,
        goal: str | None = None,
        cloud_budget_ok: bool = True,
    ) -> AdapterResult:
        del deadline_seconds
        research_goal = (goal or DEFAULT_GOAL).strip()
        safe, reason = goal_is_safe(research_goal)
        if not safe:
            return AdapterResult(self.name, "error", errors=[reason])

        if dry_run:
            return self._discover_from_fixture(goal=research_goal)

        if self.in_docker:
            return AdapterResult(
                self.name,
                "needs_setup",
                errors=[
                    "Jev/SocAI Instagram research runs on the Windows host only "
                    "(Chrome + socai). Use host CLI or dry-run fixtures inside Docker."
                ],
                metadata={"host_only": True},
            )

        ready, msg = self._checkout_ready()
        if not ready:
            return AdapterResult(self.name, "needs_setup", errors=[msg])

        socai_ok, socai_msg = self._socai_ready()
        if not socai_ok:
            return AdapterResult(self.name, "needs_setup", errors=[socai_msg], warnings=[msg])

        choice = choose_decision_provider(
            local_kev_enabled=self.local_kev_enabled,
            openrouter_enabled=self.openrouter_enabled and cloud_budget_ok,
            openrouter_key_present=bool(self.openrouter_api_key and self.openrouter_api_key.strip()),
            preferred=self.preferred_decision_provider,
            kev_url=self.kev_url,
            kev_model=self.kev_model,
        )
        if choice.provider == "none":
            return AdapterResult(
                self.name,
                "needs_setup",
                errors=[choice.reason],
                warnings=[socai_msg],
                metadata={"decision_provider": choice.provider},
            )
        if choice.provider == "openrouter" and not cloud_budget_ok:
            return AdapterResult(
                self.name,
                "partial",
                errors=["Shared cloud budget exhausted; Jev OpenRouter fallback disabled"],
                metadata={"decision_provider": "none", "budget_blocked": True},
            )

        return self._run_search(goal=research_goal, choice=choice)

    def _discover_from_fixture(self, *, goal: str) -> AdapterResult:
        if not self.fixture_path.exists():
            return AdapterResult(
                self.name,
                "error",
                errors=[f"Missing Jev fixture: {self.fixture_path}"],
            )
        payload = json.loads(self.fixture_path.read_text(encoding="utf-8-sig"))
        normalized = parse_jev_run(payload)
        if normalized["forbidden_actions_seen"]:
            return AdapterResult(
                self.name,
                "error",
                errors=[
                    "Fixture contained forbidden write actions: "
                    + ", ".join(normalized["forbidden_actions_seen"])
                ],
            )
        artifact = raw_artifacts_dir() / "jev_social_dry_run.json"
        artifact.write_text(
            json.dumps(
                {
                    "goal": goal,
                    "pin": {"jev": PINNED_JEV_RELEASE, "socai": PINNED_SOCAI_RELEASE},
                    "normalized": normalized,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        status = "dry_run"
        warnings = [
            "DRY-RUN: Jev Instagram fixture (no Chrome / socai / Kev invoked).",
            "Read-only allowlist enforced; report synthesis off.",
        ]
        if normalized["gate"]:
            warnings.append(f"Fixture reports access gate: {normalized['stop_reason']}")
            status = "dry_run"
        return AdapterResult(
            self.name,
            status,
            items=normalized["items"],
            warnings=warnings,
            artifact_path=str(artifact),
            metadata={
                "normalized": normalized,
                "goal": goal,
                "pin": {"jev": PINNED_JEV_RELEASE, "commit": PINNED_JEV_COMMIT, "socai": PINNED_SOCAI_RELEASE},
                "decision_provider": "fixture",
                "read_only": True,
            },
        )

    def _run_search(self, *, goal: str, choice: DecisionProviderChoice) -> AdapterResult:
        env = build_child_env(
            choice=choice,
            openrouter_api_key=self.openrouter_api_key,
        )
        argv = [
            self.node_executable,
            str(self.paths.bin_js),
            "search",
            goal,
            "--platform",
            "instagram",
            "--limit",
            str(self.result_limit),
            "--max-steps",
            str(self.max_steps),
        ]
        # Bound wall clock loosely by steps (browser work is slow).
        timeout = max(120, self.max_steps * 45)
        try:
            completed = subprocess.run(
                argv,
                cwd=str(self.paths.root),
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
                "partial",
                errors=[f"Jev search timed out after {timeout}s"],
                metadata={"decision_provider": choice.provider},
            )
        except Exception as exc:  # noqa: BLE001
            return AdapterResult(self.name, "error", errors=[str(exc)])

        stdout = (completed.stdout or "").strip()
        stderr = (completed.stderr or "").strip()
        if completed.returncode != 0 and not stdout:
            return AdapterResult(
                self.name,
                "error",
                errors=[
                    f"Jev exited {completed.returncode}: {(stderr or stdout)[:800]}"
                ],
                metadata={"decision_provider": choice.provider},
            )

        try:
            payload = self._extract_json(stdout)
        except (json.JSONDecodeError, ValueError) as exc:
            return AdapterResult(
                self.name,
                "error",
                errors=[f"Could not parse Jev JSON: {exc}"],
                metadata={"stdout_tail": stdout[-400:], "decision_provider": choice.provider},
            )

        safe_payload = strip_sensitive_fields(payload)
        normalized = parse_jev_run(safe_payload if isinstance(safe_payload, dict) else payload)
        if normalized["forbidden_actions_seen"]:
            return AdapterResult(
                self.name,
                "error",
                errors=[
                    "Jev run included forbidden write actions — aborting normalize: "
                    + ", ".join(normalized["forbidden_actions_seen"])
                ],
                metadata={"decision_provider": choice.provider},
            )

        stamp = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y%m%d-%H%M%S")
        artifact = raw_artifacts_dir() / f"jev_social_{stamp}.json"
        artifact.write_text(
            json.dumps(
                {
                    "goal": goal,
                    "decision_provider": choice.provider,
                    "decision_reason": choice.reason,
                    "normalized": normalized,
                    "raw": safe_payload,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        run_status = str(normalized["status"])
        if normalized["gate"]:
            adapter_status = "partial"
        elif run_status == "completed":
            adapter_status = "ok"
        elif run_status in {"partial", "blocked"}:
            adapter_status = "partial"
        else:
            adapter_status = "partial" if normalized["items"] else "error"

        warnings = [choice.reason, f"stopReason={normalized['stop_reason'][:240]}"]
        if not normalized["items"] and normalized["gate"]:
            warnings.append("Access/login gate — no Instagram evidence claimed as researched")

        return AdapterResult(
            self.name,
            adapter_status,
            items=normalized["items"],
            warnings=warnings,
            errors=[] if normalized["items"] or normalized["gate"] else [
                f"Jev returned no items (status={run_status})"
            ],
            artifact_path=str(artifact),
            metadata={
                "normalized": normalized,
                "goal": goal,
                "decision_provider": choice.provider,
                "max_steps": self.max_steps,
                "read_only": True,
                "report_synthesis": False,
                "pin": {"jev": PINNED_JEV_RELEASE, "socai": PINNED_SOCAI_RELEASE},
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
