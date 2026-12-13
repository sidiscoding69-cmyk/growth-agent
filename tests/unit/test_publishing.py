"""Chrome launcher and URL allowlist — no auto-post path."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.publishing import AUTO_POST_SUPPORTED
from app.publishing.chrome_launcher import ChromeLaunchRequest, build_chrome_argv, launch_chrome
from app.publishing.url_validator import UrlValidationError, validate_publish_url


def test_auto_post_disabled() -> None:
    assert AUTO_POST_SUPPORTED is False


def test_url_allowlist() -> None:
    v = validate_publish_url("https://www.youtube.com/watch?v=abc&utm_source=x")
    assert "utm_source" not in v.canonical
    with pytest.raises(UrlValidationError):
        validate_publish_url("javascript:alert(1)")
    with pytest.raises(UrlValidationError):
        validate_publish_url("https://evil.example.com/post")
    with pytest.raises(UrlValidationError):
        validate_publish_url("https://127.0.0.1/secret")


def test_chrome_argv_no_shell(tmp_path: Path) -> None:
    chrome = tmp_path / "chrome.exe"
    chrome.write_text("fake", encoding="utf-8")
    user_data = tmp_path / "User Data"
    user_data.mkdir()
    argv = build_chrome_argv(
        ChromeLaunchRequest(
            chrome_executable=chrome,
            user_data_dir=user_data,
            profile_directory="Profile 2",
            url="https://www.reddit.com/r/test/comments/abc/title/",
        )
    )
    assert argv[0] == str(chrome)
    assert any(a.startswith("--user-data-dir=") for a in argv)
    assert "--profile-directory=Profile 2" in argv
    assert "--new-window" in argv
    assert argv[-1].startswith("https://")
    # Ensure we did not build a single shell string
    assert all(isinstance(a, str) for a in argv)


def test_launch_dry_run(tmp_path: Path) -> None:
    chrome = tmp_path / "chrome.exe"
    chrome.write_bytes(b"MZ")
    result = launch_chrome(
        ChromeLaunchRequest(
            chrome_executable=chrome,
            user_data_dir=tmp_path / "ud",
            profile_directory="Default",
            url="https://instagram.com/p/abc/",
        ),
        dry_run=True,
    )
    assert result.ok is True
    assert result.pid is None
