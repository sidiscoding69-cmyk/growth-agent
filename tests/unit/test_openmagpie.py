"""OpenMagpie webhook parser and adapter dry-run."""

from __future__ import annotations

import json
from pathlib import Path

from app.adapters.openmagpie import (
    BLOCKED_SOURCE_KINDS,
    LOCAL_TICK_COMMANDS,
    OpenMagpieAdapter,
    parse_webhook_payload,
)
from app.paths import integrations_dir, project_root


def test_parse_filters_blocked_kinds() -> None:
    payload = {
        "items": [
            {
                "key": "reddit_subreddit:x",
                "source": {"label": "r/test", "kind": "reddit_subreddit"},
                "item": {"title": "hi", "url": "https://www.reddit.com/r/test/comments/1/x/"},
            },
            {
                "key": "hn_feed:1",
                "source": {"label": "HN", "kind": "hn_feed"},
                "item": {
                    "title": "Ask HN",
                    "url": "https://news.ycombinator.com/item?id=1",
                    "body": "discussion",
                },
            },
            {
                "key": "youtube_search:1",
                "source": {"label": "YT", "kind": "youtube_search"},
                "item": {"title": "vid", "url": "https://www.youtube.com/watch?v=1"},
            },
        ]
    }
    items = parse_webhook_payload(payload)
    assert len(items) == 1
    assert items[0]["platform"] == "hacker_news"
    assert items[0]["source_adapter"] == "openmagpie"
    assert "reddit_subreddit" in BLOCKED_SOURCE_KINDS


def test_dry_run_fixture_adapter() -> None:
    adapter = OpenMagpieAdapter()
    result = adapter.discover(dry_run=True)
    assert result.status == "dry_run"
    assert len(result.items) >= 1
    assert all(i["source_adapter"] == "openmagpie" for i in result.items)


def test_local_tick_commands_match_makefile() -> None:
    # Guardrail: keep in sync with make/local.mk local-tick target
    assert "poll_due_feeds" in LOCAL_TICK_COMMANDS
    assert "process_due_watches" in LOCAL_TICK_COMMANDS
    mk = integrations_dir() / "openmagpie" / "repo" / "make" / "local.mk"
    if mk.exists():
        text = mk.read_text(encoding="utf-8")
        for cmd in LOCAL_TICK_COMMANDS:
            assert cmd in text


def test_pin_checkout_present() -> None:
    repo = integrations_dir() / "openmagpie" / "repo"
    assert repo.exists()
    assert (repo / "LICENSE").exists()
    license_text = (repo / "LICENSE").read_text(encoding="utf-8", errors="ignore")
    assert "Apache" in license_text


def test_fixture_file_valid_json() -> None:
    path = project_root() / "tests" / "fixtures" / "openmagpie_webhook.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert "items" in data
