"""Deterministic URL normalization and opportunity mapping."""

from __future__ import annotations

import hashlib
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "utm_id",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "si",
    "feature",
    "ref",
    "ref_src",
}


def canonicalize_url(url: str) -> str:
    """Normalize a public https URL for deduplication."""
    raw = (url or "").strip()
    if not raw:
        raise ValueError("Empty URL")
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme!r}")
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    # Drop default ports
    netloc = host
    path = parsed.path or "/"
    path = re.sub(r"/{2,}", "/", path)
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in TRACKING_PARAMS
    ]
    query_pairs.sort()
    query = urlencode(query_pairs, doseq=True)
    # YouTube watch URLs: keep only v=
    if host in {"youtube.com", "m.youtube.com", "youtube-nocookie.com"} and path == "/watch":
        v = dict(query_pairs).get("v")
        query = urlencode([("v", v)]) if v else query
    if host == "youtu.be" and path.strip("/"):
        video_id = path.strip("/")
        host = "youtube.com"
        path = "/watch"
        query = urlencode([("v", video_id)])
    return urlunparse(("https", host, path, "", query, ""))


def canonical_source_key(
    *,
    platform: str,
    source_url: str,
    source_external_id: str | None = None,
) -> str:
    if source_external_id:
        return f"{platform}:{source_external_id}"
    canonical = canonicalize_url(source_url)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
    return f"{platform}:url:{digest}:{canonical}"


def content_hash(title: str | None, excerpt: str | None) -> str:
    blob = f"{(title or '').strip().lower()}\n{(excerpt or '').strip().lower()}"
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def map_raw_to_opportunity_fields(raw: dict[str, Any]) -> dict[str, Any]:
    """Map a fixture/adapter dict into Opportunity column fields (no DB write)."""
    platform = str(raw["platform"])
    source_url = str(raw["source_url"])
    external_id = raw.get("source_external_id")
    return {
        "platform": platform,
        "source_adapter": str(raw.get("source_adapter", "fixture")),
        "source_external_id": external_id,
        "source_url": canonicalize_url(source_url),
        "canonical_source_key": canonical_source_key(
            platform=platform,
            source_url=source_url,
            source_external_id=external_id,
        ),
        "author_display_name": raw.get("author_display_name"),
        "community_name": raw.get("community_name"),
        "title": raw.get("title"),
        "content_excerpt": raw.get("content_excerpt"),
        "campaign_id": raw.get("campaign_id"),
        "evidence": list(raw.get("evidence") or []),
        "source_metadata": dict(raw.get("source_metadata") or {}),
        "recommended_action": raw.get("recommended_action", "comment"),
        "promotion_allowed": raw.get("promotion_allowed", "unknown"),
    }
