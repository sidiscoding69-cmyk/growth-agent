"""Allowlist URL validation before Chrome launch."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse

from app.services.normalization import canonicalize_url

ALLOWED_HOST_SUFFIXES = (
    "youtube.com",
    "youtu.be",
    "instagram.com",
    "reddit.com",
    "old.reddit.com",
    "news.ycombinator.com",
    "producthunt.com",
)


@dataclass(frozen=True)
class ValidatedUrl:
    original: str
    canonical: str
    host: str


class UrlValidationError(ValueError):
    pass


def _host_allowed(host: str) -> bool:
    host = host.lower().removeprefix("www.")
    return any(host == suffix or host.endswith("." + suffix) for suffix in ALLOWED_HOST_SUFFIXES)


def validate_publish_url(url: str) -> ValidatedUrl:
    raw = (url or "").strip()
    if not raw:
        raise UrlValidationError("Empty URL")
    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme in {"javascript", "data", "file", "vbscript"}:
        raise UrlValidationError(f"Rejected dangerous scheme: {scheme}")
    if scheme != "https":
        raise UrlValidationError("Only https:// URLs are allowed for Open & Copy")
    host = (parsed.hostname or "").lower()
    if not host:
        raise UrlValidationError("URL missing host")
    if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
        raise UrlValidationError("Localhost URLs are not allowed")
    if not _host_allowed(host):
        raise UrlValidationError(f"Host not in allowlist: {host}")
    canonical = canonicalize_url(raw)
    return ValidatedUrl(original=raw, canonical=canonical, host=host.removeprefix("www."))
