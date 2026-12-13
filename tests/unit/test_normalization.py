"""URL canonicalization and scoring arithmetic."""

from __future__ import annotations

import pytest

from app.ai.quality_checks import check_draft
from app.ai.scoring import weighted_overall
from app.services.normalization import canonicalize_url, canonical_source_key


def test_canonicalize_strips_utm_and_www() -> None:
    url = "https://www.youtube.com/watch?v=abc123&utm_source=twitter&feature=share"
    assert canonicalize_url(url) == "https://youtube.com/watch?v=abc123"


def test_youtu_be_expands() -> None:
    assert canonicalize_url("https://youtu.be/abc123") == "https://youtube.com/watch?v=abc123"


def test_rejects_javascript() -> None:
    with pytest.raises(ValueError):
        canonicalize_url("javascript:alert(1)")


def test_canonical_source_key_prefers_external_id() -> None:
    key = canonical_source_key(
        platform="youtube",
        source_url="https://youtube.com/watch?v=abc",
        source_external_id="abc",
    )
    assert key == "youtube:abc"


def test_weighted_overall_and_prohibition_cap() -> None:
    score = weighted_overall(
        audience_fit=100,
        conversation_potential=100,
        contextual_relevance=100,
        engagement_quality=100,
        promotion_suitability=100,
        promotion_allowed="prohibited",
    )
    assert score <= 40.0


def test_disclosure_required_when_oldo_mentioned() -> None:
    bad = check_draft(
        "Check out oldo.social for conversations.",
        promotion_allowed="allowed",
    )
    assert bad.disclosure_required is True
    assert bad.disclosure_ok is False
    assert bad.ok is False

    good = check_draft(
        "If you like topic-led chats, oldo.social is neat — I'm part of the Oldo team.",
        promotion_allowed="allowed",
        source_title="topic-led conversations online",
    )
    assert good.ok is True
