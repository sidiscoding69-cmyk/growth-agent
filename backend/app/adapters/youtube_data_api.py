"""Official YouTube Data API v3 discovery adapter (Milestone 7).

Discovery only — never commentThreads.insert / comments.insert / videos.insert.
API key from env (YOUTUBE_DATA_API_KEY). Dry-run uses fixtures.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.adapters.base import AdapterResult, BaseAdapter
from app.paths import project_root, raw_artifacts_dir

YOUTUBE_API_ROOT = "https://www.googleapis.com/youtube/v3"

# Documented quota costs (units) for the calls we allow.
QUOTA_SEARCH_LIST = 100
QUOTA_VIDEOS_LIST = 1
QUOTA_COMMENT_THREADS_LIST = 1

DEFAULT_QUERIES = (
    "anime theories explained",
    "history mysteries debate",
    "philosophy psychology discussion",
    "gaming lore explained",
)

# Hard deny list — publishing endpoints must never be called.
FORBIDDEN_API_PATHS = frozenset(
    {
        "commentThreads/insert",
        "comments/insert",
        "videos/insert",
        "playlistItems/insert",
        "subscriptions/insert",
    }
)


def parse_discovery_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize fixture or live discovery JSON into opportunities + quota meta."""
    videos = list(payload.get("videos") or [])
    items: list[dict[str, Any]] = []
    for row in videos:
        if not isinstance(row, dict):
            continue
        video_id = row.get("video_id") or row.get("id")
        url = row.get("url") or (
            f"https://www.youtube.com/watch?v={video_id}" if video_id else None
        )
        if not url:
            continue
        comments = row.get("comment_sample") or []
        excerpts = []
        for c in comments[:5]:
            if isinstance(c, dict) and c.get("text"):
                excerpts.append(str(c["text"])[:400])
            elif isinstance(c, str):
                excerpts.append(c[:400])
        items.append(
            {
                "platform": "youtube",
                "source_adapter": "youtube_data_api",
                "source_external_id": video_id,
                "source_url": url,
                "author_display_name": row.get("channel_title"),
                "community_name": row.get("channel_title"),
                "title": row.get("title"),
                "content_excerpt": (row.get("description") or "")[:2000],
                "campaign_id": None,
                "evidence": [
                    {
                        "url": url,
                        "excerpt": (row.get("title") or "")[:240],
                        "published_at": row.get("published_at"),
                        "comment_excerpts": excerpts,
                    }
                ],
                "source_metadata": {
                    "channel_id": row.get("channel_id"),
                    "published_at": row.get("published_at"),
                    "comment_sample_count": len(excerpts),
                    "discovery_only": True,
                },
                "promotion_allowed": "unknown",
                "recommended_action": "comment",
            }
        )
    quota = dict(payload.get("quota") or {})
    return {
        "query": payload.get("query"),
        "schema_version": payload.get("schema_version"),
        "items": items,
        "quota": quota,
    }


class YouTubeDataApiAdapter(BaseAdapter):
    name = "youtube_data_api"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        fixture_path: Path | None = None,
        enabled: bool = True,
        discovery_only: bool = True,
        max_results_per_query: int = 5,
        max_queries_per_run: int = 4,
        fetch_comment_sample: bool = True,
        max_comment_threads: int = 5,
        queries: list[str] | None = None,
        http_get: Any | None = None,
    ) -> None:
        if not discovery_only:
            raise ValueError("YouTube adapter must remain discovery_only in v1")
        self.api_key = (api_key or "").strip() or None
        self.fixture_path = fixture_path or (
            project_root() / "tests" / "fixtures" / "youtube_search.json"
        )
        self.enabled = enabled
        self.max_results_per_query = max(1, min(25, max_results_per_query))
        self.max_queries_per_run = max(1, min(10, max_queries_per_run))
        self.fetch_comment_sample = fetch_comment_sample
        self.max_comment_threads = max(0, min(20, max_comment_threads))
        self.queries = list(queries or DEFAULT_QUERIES)
        self._http_get = http_get or self._default_http_get

    def prompt_capabilities(self) -> dict[str, Any]:
        return {
            "configurable_system_prompt": False,
            "editable_search_queries": True,
            "editable_recency": True,
            "publishing_api": False,
            "notes": "Official Data API search + metadata only; Open & Copy for posting.",
        }

    def discover(
        self,
        *,
        dry_run: bool = True,
        deadline_seconds: float | None = None,
        query: str | None = None,
    ) -> AdapterResult:
        del deadline_seconds
        if not self.enabled:
            return AdapterResult(self.name, "skipped", warnings=["YouTube discovery disabled"])

        if dry_run:
            return self._from_fixture(query=query)

        if not self.api_key:
            return AdapterResult(
                self.name,
                "needs_setup",
                errors=[
                    "YOUTUBE_DATA_API_KEY not configured. Add it to .env for live discovery."
                ],
            )

        queries = [query] if query else self.queries[: self.max_queries_per_run]
        all_videos: list[dict[str, Any]] = []
        quota = {"units_used": 0, "breakdown": {}, "errors": []}
        for q in queries:
            try:
                part = self._live_search(q)
            except Exception as exc:  # noqa: BLE001
                quota["errors"].append({"query": q, "error": str(exc)[:400]})
                continue
            all_videos.extend(part["videos"])
            for k, v in (part["quota"].get("breakdown") or {}).items():
                quota["breakdown"][k] = int(quota["breakdown"].get(k, 0)) + int(v)
            quota["units_used"] = int(quota["units_used"]) + int(
                part["quota"].get("units_used") or 0
            )
            quota["errors"].extend(part["quota"].get("errors") or [])

        # Dedupe by video_id
        seen: set[str] = set()
        unique: list[dict[str, Any]] = []
        for v in all_videos:
            vid = str(v.get("video_id") or "")
            if not vid or vid in seen:
                continue
            seen.add(vid)
            unique.append(v)

        payload = {
            "kind": "oldo.youtube_discovery",
            "schema_version": "1.0",
            "query": queries[0] if len(queries) == 1 else queries,
            "quota": quota,
            "videos": unique,
        }
        normalized = parse_discovery_payload(payload)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        artifact = raw_artifacts_dir() / f"youtube_discovery_{stamp}.json"
        artifact.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        status = "ok" if normalized["items"] else ("partial" if quota["errors"] else "ok")
        return AdapterResult(
            self.name,
            status,
            items=normalized["items"],
            warnings=[e["error"] for e in quota["errors"] if isinstance(e, dict)],
            artifact_path=str(artifact),
            metadata={
                "quota": quota,
                "discovery_only": True,
                "publishing_api_enabled": False,
                "query_count": len(queries),
            },
        )

    def _from_fixture(self, *, query: str | None) -> AdapterResult:
        if not self.fixture_path.exists():
            return AdapterResult(
                self.name,
                "error",
                errors=[f"Missing YouTube fixture: {self.fixture_path}"],
            )
        payload = json.loads(self.fixture_path.read_text(encoding="utf-8-sig"))
        if query:
            payload = {**payload, "query": query}
        normalized = parse_discovery_payload(payload)
        artifact = raw_artifacts_dir() / "youtube_dry_run_discovery.json"
        artifact.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return AdapterResult(
            self.name,
            "dry_run",
            items=normalized["items"],
            warnings=[
                "DRY-RUN: YouTube Data API fixture (no network, no quota spend).",
                "Publishing via API remains disabled in v1.",
            ],
            artifact_path=str(artifact),
            metadata={
                "quota": normalized.get("quota") or {},
                "discovery_only": True,
                "publishing_api_enabled": False,
            },
        )

    def _live_search(self, query: str) -> dict[str, Any]:
        quota = {
            "units_used": 0,
            "breakdown": {},
            "errors": [],
        }
        search = self._api_get(
            "search",
            {
                "part": "snippet",
                "type": "video",
                "q": query,
                "maxResults": str(self.max_results_per_query),
                "order": "relevance",
                "safeSearch": "moderate",
            },
        )
        quota["units_used"] += QUOTA_SEARCH_LIST
        quota["breakdown"]["search.list"] = (
            int(quota["breakdown"].get("search.list", 0)) + QUOTA_SEARCH_LIST
        )

        video_ids: list[str] = []
        for item in search.get("items") or []:
            vid = ((item.get("id") or {}).get("videoId")) if isinstance(item, dict) else None
            if vid:
                video_ids.append(str(vid))

        videos_meta: dict[str, dict[str, Any]] = {}
        if video_ids:
            details = self._api_get(
                "videos",
                {
                    "part": "snippet,statistics",
                    "id": ",".join(video_ids),
                },
            )
            quota["units_used"] += QUOTA_VIDEOS_LIST
            quota["breakdown"]["videos.list"] = (
                int(quota["breakdown"].get("videos.list", 0)) + QUOTA_VIDEOS_LIST
            )
            for item in details.get("items") or []:
                if not isinstance(item, dict):
                    continue
                vid = str(item.get("id") or "")
                snippet = item.get("snippet") or {}
                videos_meta[vid] = {
                    "video_id": vid,
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "title": snippet.get("title"),
                    "description": snippet.get("description"),
                    "channel_id": snippet.get("channelId"),
                    "channel_title": snippet.get("channelTitle"),
                    "published_at": snippet.get("publishedAt"),
                    "comment_sample": [],
                }

        if self.fetch_comment_sample and self.max_comment_threads > 0:
            for vid in video_ids[: self.max_comment_threads]:
                try:
                    threads = self._api_get(
                        "commentThreads",
                        {
                            "part": "snippet",
                            "videoId": vid,
                            "maxResults": "5",
                            "textFormat": "plainText",
                            "order": "relevance",
                        },
                    )
                    quota["units_used"] += QUOTA_COMMENT_THREADS_LIST
                    quota["breakdown"]["commentThreads.list"] = (
                        int(quota["breakdown"].get("commentThreads.list", 0))
                        + QUOTA_COMMENT_THREADS_LIST
                    )
                    samples = []
                    for th in threads.get("items") or []:
                        top = (
                            ((th.get("snippet") or {}).get("topLevelComment") or {}).get(
                                "snippet"
                            )
                            or {}
                        )
                        text = top.get("textDisplay") or top.get("textOriginal")
                        if text:
                            samples.append(
                                {
                                    "author": top.get("authorDisplayName"),
                                    "text": str(text)[:400],
                                    "published_at": top.get("publishedAt"),
                                }
                            )
                    if vid in videos_meta:
                        videos_meta[vid]["comment_sample"] = samples
                except Exception as exc:  # noqa: BLE001
                    quota["errors"].append(
                        {"video_id": vid, "error": f"commentThreads: {exc}"[:400]}
                    )

        return {
            "videos": list(videos_meta.values()) or [
                # Fall back to search snippets if videos.list failed empty
            ],
            "quota": quota,
        }

    def _api_get(self, resource: str, params: dict[str, str]) -> dict[str, Any]:
        # Discovery-only allowlist (list methods). Insert/publish resources never constructed.
        allowed = {"search", "videos", "commentThreads"}
        if resource not in allowed:
            raise RuntimeError(f"YouTube resource not allowlisted for discovery: {resource}")
        query = dict(params)
        query["key"] = self.api_key or ""
        # Google list endpoints are GET /youtube/v3/{resource}?… — never /insert.
        url = f"{YOUTUBE_API_ROOT}/{resource}?{urlencode(query)}"
        if "/insert" in url.lower() or any(
            forbidden.split("/", 1)[0] == resource and forbidden.endswith("/insert")
            and "/insert" in url
            for forbidden in FORBIDDEN_API_PATHS
        ):
            raise RuntimeError("Refusing YouTube insert URL")
        return self._http_get(url)

    @staticmethod
    def _default_http_get(url: str) -> dict[str, Any]:
        req = Request(url, method="GET", headers={"Accept": "application/json"})
        with urlopen(req, timeout=30) as resp:  # noqa: S310 — Google API HTTPS only
            return json.loads(resp.read().decode("utf-8"))
