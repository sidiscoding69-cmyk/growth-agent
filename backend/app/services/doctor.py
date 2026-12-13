"""Offline doctor checks — never crash; report actionable warnings."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal
from urllib.error import URLError
from urllib.request import urlopen

from app.config.loader import (
    ConfigError,
    load_app_config,
    load_env_settings,
    load_integrations_yaml,
    load_schedule_yaml,
)
from app.config.schema import AppConfig, EnvSettings
from app.db.seed import seed_from_config
from app.db.session import init_db, session_scope
from app.paths import config_dir, data_dir, db_path, integrations_dir, project_root

Severity = Literal["ok", "warning", "error", "needs_setup"]


@dataclass
class CheckResult:
    name: str
    status: Severity
    message: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class DoctorReport:
    overall: Severity
    checks: list[CheckResult]
    project_root: str
    python_version: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall": self.overall,
            "project_root": self.project_root,
            "python_version": self.python_version,
            "checks": [asdict(c) for c in self.checks],
        }


def _run_version(cmd: list[str]) -> tuple[bool, str]:
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=10,
            shell=False,
            check=False,
        )
        out = (completed.stdout or completed.stderr or "").strip()
        return completed.returncode == 0, out.splitlines()[0] if out else ""
    except FileNotFoundError:
        return False, "not found"
    except Exception as exc:  # noqa: BLE001 — doctor must not crash
        return False, str(exc)


def _default_chrome_paths() -> list[Path]:
    return [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path.home() / r"AppData\Local\Google\Chrome\Application\chrome.exe",
    ]


def check_python() -> CheckResult:
    major, minor = sys.version_info[:2]
    version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if (major, minor) < (3, 12):
        return CheckResult(
            "python",
            "error",
            f"Python {version} found; require 3.12+",
            {"version": version},
        )
    return CheckResult("python", "ok", f"Python {version}", {"version": version})


def check_config() -> tuple[CheckResult, AppConfig | None]:
    try:
        config = load_app_config()
        return (
            CheckResult(
                "config",
                "ok",
                f"Loaded campaigns.yaml with {len(config.campaigns)} campaigns",
                {"campaigns": [c.id for c in config.campaigns]},
            ),
            config,
        )
    except ConfigError as exc:
        return CheckResult("config", "error", str(exc)), None


def check_schedule() -> CheckResult:
    try:
        data = load_schedule_yaml()
        times = [
            data.get("batches", {}).get("morning", {}).get("time"),
            data.get("batches", {}).get("afternoon", {}).get("time"),
            data.get("batches", {}).get("evening", {}).get("time"),
        ]
        return CheckResult(
            "schedule",
            "ok",
            f"Schedule loaded (times: {times})",
            {"times": times},
        )
    except ConfigError as exc:
        return CheckResult("schedule", "error", str(exc))


def check_env() -> tuple[CheckResult, EnvSettings]:
    settings = load_env_settings()
    missing: list[str] = []
    notes: list[str] = []
    if not settings.has_openrouter():
        missing.append("OPENROUTER_API_KEY (optional; enables hybrid quality pass)")
        notes.append("Running without OpenRouter → local-only model mode")
    if not settings.has_youtube_key():
        missing.append("YOUTUBE_DATA_API_KEY (required for live YouTube discovery)")
    status: Severity = "warning" if missing else "ok"
    return (
        CheckResult(
            "env_secrets",
            status,
            "Environment loaded"
            + (f"; missing optional/required keys: {', '.join(missing)}" if missing else ""),
            {
                "has_openrouter": settings.has_openrouter(),
                "has_youtube": settings.has_youtube_key(),
                "bind_host": settings.oldo_bind_host,
                "notes": notes,
            },
        ),
        settings,
    )


def check_database(config: AppConfig | None) -> CheckResult:
    try:
        path = init_db()
        if config is not None:
            with session_scope() as session:
                seed_from_config(session, config)
        return CheckResult(
            "database",
            "ok",
            f"SQLite ready at {path}",
            {"path": str(path)},
        )
    except Exception as exc:  # noqa: BLE001
        return CheckResult("database", "error", f"Database init failed: {exc}")


def check_ollama(config: AppConfig | None, settings: EnvSettings | None = None) -> CheckResult:
    model = config.models.local.model if config else "qwen3.5:2b"
    configured = config.models.local.base_url if config else "http://127.0.0.1:11434/v1"
    env = settings or load_env_settings()
    base = env.ollama_base_url(configured)
    # Derive /api/tags from OpenAI-compatible or bare host URL
    root = base[: -len("/v1")] if base.endswith("/v1") else base
    tags_url = f"{root}/api/tags"

    ok, version = _run_version(["ollama", "--version"])
    # In Docker the CLI is usually absent; still probe the HTTP API (host Ollama).
    try:
        with urlopen(tags_url, timeout=3) as resp:  # noqa: S310 — configured local/host URL only
            payload = json.loads(resp.read().decode("utf-8"))
        names = [m.get("name", "") for m in payload.get("models", [])]
        has_model = any(model in name or name.startswith(model.split(":")[0]) for name in names)
        cli_note = version if ok else "CLI not in container (OK for hybrid Docker)"
        if not has_model:
            return CheckResult(
                "ollama",
                "warning",
                f"Ollama reachable at {tags_url} but model {model!r} not pulled. "
                f"On the host run: ollama pull {model}",
                {"version": cli_note, "models": names, "base_url": base},
            )
        return CheckResult(
            "ollama",
            "ok",
            f"Ollama API reachable; model {model} present ({cli_note})",
            {"version": cli_note, "models": names, "base_url": base},
        )
    except (URLError, TimeoutError, OSError, json.JSONDecodeError):
        if not ok:
            return CheckResult(
                "ollama",
                "warning",
                "Ollama not reachable. Install/start Ollama on the host and pull qwen3.5:2b. "
                "In Docker set OLDO_OLLAMA_BASE_URL=http://host.docker.internal:11434/v1",
                {"base_url": base, "tags_url": tags_url},
            )
        return CheckResult(
            "ollama",
            "warning",
            f"Ollama CLI found ({version}) but daemon not reachable at {tags_url}. "
            "Start Ollama on the host before running AI stages.",
            {"version": version, "base_url": base},
        )


def check_node_pnpm() -> list[CheckResult]:
    results: list[CheckResult] = []
    ok, version = _run_version(["node", "--version"])
    if ok:
        results.append(CheckResult("node", "ok", f"Node {version}", {"version": version}))
    else:
        results.append(
            CheckResult(
                "node",
                "warning",
                "Node.js not found. Need Node 22+ for Jev Social / frontend.",
            )
        )
    pnpm_bin = shutil.which("pnpm.cmd") or shutil.which("pnpm") or "pnpm"
    ok, version = _run_version([pnpm_bin, "--version"])
    if ok:
        results.append(
            CheckResult("pnpm", "ok", f"pnpm {version}", {"version": version, "path": pnpm_bin})
        )
    else:
        results.append(
            CheckResult(
                "pnpm",
                "warning",
                "pnpm not found. Required for OctoSift one-shot scans. Install: npm install -g pnpm",
            )
        )
    return results


def check_chrome() -> CheckResult:
    found = next((p for p in _default_chrome_paths() if p.exists()), None)
    if found:
        return CheckResult(
            "chrome",
            "ok",
            f"Chrome executable found at {found}",
            {"path": str(found)},
        )
    which = shutil.which("chrome") or shutil.which("google-chrome")
    if which:
        return CheckResult("chrome", "ok", f"Chrome on PATH: {which}", {"path": which})
    return CheckResult(
        "chrome",
        "warning",
        "Chrome not found in default locations. Configure chrome_executable_path per team identity.",
    )


def check_integrations() -> list[CheckResult]:
    results: list[CheckResult] = []
    try:
        meta = load_integrations_yaml()
    except ConfigError as exc:
        return [CheckResult("integrations_yaml", "error", str(exc))]

    lock_path = integrations_dir() / "integrations.lock.yaml"
    if not lock_path.exists():
        results.append(
            CheckResult(
                "integrations_lock",
                "needs_setup",
                f"Missing {lock_path.name}. Pin upstream releases before enabling live adapters.",
            )
        )
    else:
        results.append(
            CheckResult("integrations_lock", "ok", "integrations.lock.yaml present")
        )

    expected = {
        "openmagpie": integrations_dir() / "openmagpie",
        "octosift": integrations_dir() / "octosift",
        "last30days": integrations_dir() / "last30days",
        "socai_jev": integrations_dir() / "socai-jev",
    }
    for name, path in expected.items():
        status_meta = (meta.get(name) or meta.get(name.replace("_", "-")) or {}).get(
            "status", "needs_setup"
        )
        # Treat placeholder-only dirs (.gitkeep) as not installed.
        meaningful = [
            p
            for p in (path.iterdir() if path.exists() else [])
            if p.name not in {".gitkeep", ".DS_Store"} and not p.name.startswith(".")
        ]
        repo_dir = path / "repo"
        installed = (
            bool(meaningful)
            or (path / ".git").exists()
            or (repo_dir.exists() and any(repo_dir.iterdir()))
        )
        lock_status = status_meta
        if name == "openmagpie" and (repo_dir / "LICENSE").exists():
            lock_status = "pinned"
        if name == "last30days" and (
            repo_dir / "skills" / "last30days" / "scripts" / "last30days.py"
        ).exists():
            lock_status = "pinned"
        if name == "socai_jev" and (repo_dir / "package.json").exists():
            lock_status = "pinned"
            # Prefer reporting pin status when Jev checkout is present even if
            # host socai CLI is still missing (separate warning via node/chrome).
        if name == "octosift" and (repo_dir / "package.json").exists():
            lock_status = "pinned"
        if installed:
            results.append(
                CheckResult(
                    f"integration_{name}",
                    "ok" if lock_status not in {"needs_setup"} else "needs_setup",
                    f"{name} present at {path} (status={lock_status})",
                    {"path": str(path), "meta_status": lock_status},
                )
            )
        else:
            results.append(
                CheckResult(
                    f"integration_{name}",
                    "needs_setup",
                    f"{name} not installed yet under {path}. Later milestone will pin and verify.",
                    {"path": str(path)},
                )
            )
    return results


def check_reddit_gate(config: AppConfig | None) -> CheckResult:
    if config is None:
        return CheckResult("reddit_gate", "warning", "Config unavailable; cannot verify Reddit gate")
    if config.reddit.live_collection_enabled:
        if not config.integrations.octosift.live_access_approval_recorded:
            return CheckResult(
                "reddit_gate",
                "error",
                "reddit.live_collection_enabled is true but live_access_approval_recorded is false",
            )
        return CheckResult(
            "reddit_gate",
            "warning",
            "Live Reddit collection enabled — ensure commercial permission is documented",
        )
    return CheckResult(
        "reddit_gate",
        "ok",
        "Live Reddit collection disabled (manual URL intake available)",
        {"block_reason": config.reddit.block_reason},
    )


def check_publishing_safety(config: AppConfig | None) -> CheckResult:
    if config is None:
        return CheckResult("publishing_safety", "warning", "Config unavailable")
    pub = config.publishing
    if pub.auto_publish_enabled or pub.allow_bulk_publish:
        return CheckResult(
            "publishing_safety",
            "error",
            "Unsafe publishing flags enabled (auto/bulk publish must stay false)",
        )
    return CheckResult(
        "publishing_safety",
        "ok",
        "Publishing mode is open_and_copy with manual submission required",
    )


def run_doctor() -> DoctorReport:
    checks: list[CheckResult] = []
    checks.append(check_python())

    config_result, config = check_config()
    checks.append(config_result)
    checks.append(check_schedule())

    env_result, settings = check_env()
    checks.append(env_result)

    # Ensure data dirs exist
    data_dir()
    config_dir()

    checks.append(check_database(config))
    checks.append(check_ollama(config, settings))
    checks.extend(check_node_pnpm())
    checks.append(check_chrome())
    checks.extend(check_integrations())
    checks.append(check_reddit_gate(config))
    checks.append(check_publishing_safety(config))
    if settings.oldo_in_docker:
        checks.append(
            CheckResult(
                "docker_hybrid",
                "ok",
                "Running in hybrid Docker mode (API in container; Chrome/Ollama expected on host)",
                {
                    "bind_host": settings.oldo_bind_host,
                    "ollama_base_url": settings.oldo_ollama_base_url,
                },
            )
        )

    # Ensure expected placeholder dirs exist for later milestones
    for sub in ("openmagpie", "octosift", "last30days", "socai-jev"):
        (integrations_dir() / sub).mkdir(parents=True, exist_ok=True)

    statuses = {c.status for c in checks}
    if "error" in statuses:
        overall: Severity = "error"
    elif "needs_setup" in statuses:
        overall = "needs_setup"
    elif "warning" in statuses:
        overall = "warning"
    else:
        overall = "ok"

    return DoctorReport(
        overall=overall,
        checks=checks,
        project_root=str(project_root()),
        python_version=sys.version.split()[0],
    )
