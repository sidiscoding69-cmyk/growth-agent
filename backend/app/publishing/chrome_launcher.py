"""Launch Chrome with a specific profile. Never shell=True. Never auto-posts."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.publishing.url_validator import UrlValidationError, validate_publish_url

# Explicit sentinel: this module must not contain Post/submit automation.
AUTO_POST_SUPPORTED = False


@dataclass(frozen=True)
class ChromeLaunchRequest:
    chrome_executable: Path
    user_data_dir: Path
    profile_directory: str
    url: str


@dataclass
class ChromeLaunchResult:
    ok: bool
    argv: list[str]
    error: str | None = None
    pid: int | None = None


def build_chrome_argv(req: ChromeLaunchRequest) -> list[str]:
    """Construct argv for Chrome. Validated URL only; no shell interpolation."""
    if AUTO_POST_SUPPORTED:
        raise RuntimeError("Auto-post must remain disabled")

    validated = validate_publish_url(req.url)
    exe = Path(req.chrome_executable)
    if not exe.exists():
        raise FileNotFoundError(f"Chrome executable not found: {exe}")
    user_data = Path(req.user_data_dir)
    profile = (req.profile_directory or "").strip()
    if not profile or any(c in profile for c in ['"', "'", "\n", "\r", "\0"]):
        raise ValueError("Invalid chrome profile directory name")

    return [
        str(exe),
        f"--user-data-dir={user_data}",
        f"--profile-directory={profile}",
        "--new-window",
        validated.canonical,
    ]


def launch_chrome(req: ChromeLaunchRequest, *, dry_run: bool = False) -> ChromeLaunchResult:
    try:
        argv = build_chrome_argv(req)
    except (UrlValidationError, FileNotFoundError, ValueError) as exc:
        return ChromeLaunchResult(ok=False, argv=[], error=str(exc))

    if dry_run:
        return ChromeLaunchResult(ok=True, argv=argv, pid=None)

    try:
        proc = subprocess.Popen(argv, shell=False)  # noqa: S603 — argv list, shell=False
    except OSError as exc:
        return ChromeLaunchResult(ok=False, argv=argv, error=str(exc))
    return ChromeLaunchResult(ok=True, argv=argv, pid=proc.pid)
