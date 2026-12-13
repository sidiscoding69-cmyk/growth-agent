"""YouTube Data API discovery adapter — fixtures, quota, no publish paths."""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlparse

import pytest

from app.adapters.youtube_data_api import (
    FORBIDDEN_API_PATHS,
    YouTubeDataApiAdapter,
    parse_discovery_payload,
)
from app.config.loader import load_app_config
from app.paths import project_root


def test_parse_fixture() -> None:
    path = project_root() / "tests" / "fixtures" / "youtube_search.json"
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    normalized = parse_discovery_payload(payload)
    assert len(normalized["items"]) == 2
    assert all(i["platform"] == "youtube" for i in normalized["items"])
    assert all(i["source_adapter"] == "youtube_data_api" for i in normalized["items"])
    assert normalized["quota"]["units_used"] == 106


def test_dry_run_adapter() -> None:
    result = YouTubeDataApiAdapter().discover(dry_run=True)
    assert result.status == "dry_run"
    assert len(result.items) >= 1
    assert result.metadata and result.metadata["discovery_only"] is True
    assert result.metadata["publishing_api_enabled"] is False


def test_live_needs_key() -> None:
    result = YouTubeDataApiAdapter(api_key=None).discover(dry_run=False)
    assert result.status == "needs_setup"
    assert any("YOUTUBE_DATA_API_KEY" in e for e in result.errors)


def test_forbidden_insert_paths() -> None:
    assert "commentThreads/insert" in FORBIDDEN_API_PATHS
    assert "comments/insert" in FORBIDDEN_API_PATHS


def test_live_search_mocked_http() -> None:
    calls: list[str] = []

    def fake_get(url: str) -> dict:
        calls.append(url)
        parsed = urlparse(url)
        assert parsed.scheme == "https"
        assert "googleapis.com/youtube/v3" in url
        assert "/insert" not in url
        resource = parsed.path.rstrip("/").split("/")[-1]
        qs = parse_qs(parsed.query)
        assert "key" in qs
        if resource == "search":
            return {
                "items": [
                    {"id": {"videoId": "abc123XYZ01"}, "snippet": {"title": "Anime theory"}}
                ]
            }
        if resource == "videos":
            return {
                "items": [
                    {
                        "id": "abc123XYZ01",
                        "snippet": {
                            "title": "Anime theory deep dive",
                            "description": "Discussion",
                            "channelId": "UCtest",
                            "channelTitle": "Theory",
                            "publishedAt": "2026-11-01T00:00:00Z",
                        },
                    }
                ]
            }
        if resource == "commentThreads":
            return {
                "items": [
                    {
                        "snippet": {
                            "topLevelComment": {
                                "snippet": {
                                    "authorDisplayName": "u1",
                                    "textDisplay": "Great take",
                                    "publishedAt": "2026-11-02T00:00:00Z",
                                }
                            }
                        }
                    }
                ]
            }
        raise AssertionError(f"unexpected resource {resource}")

    adapter = YouTubeDataApiAdapter(
        api_key="test-key",
        queries=["anime theories"],
        max_queries_per_run=1,
        max_results_per_query=3,
        max_comment_threads=1,
        http_get=fake_get,
    )
    result = adapter.discover(dry_run=False)
    assert result.status == "ok"
    assert len(result.items) == 1
    assert result.items[0]["source_url"].endswith("abc123XYZ01")
    assert result.metadata["quota"]["units_used"] >= 100
    assert any("search?" in c for c in calls)
    assert not any("insert" in c for c in calls)


def test_config_discovery_only() -> None:
    cfg = load_app_config()
    assert cfg.integrations.youtube_data_api.discovery_only is True
    assert cfg.integrations.youtube_data_api.publishing_api_enabled is False
    with pytest.raises(ValueError):
        YouTubeDataApiAdapter(discovery_only=False)
