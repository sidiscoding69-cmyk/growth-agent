"""Prompt Studio → live drafting resolution."""

from __future__ import annotations

from pathlib import Path

from app.ai.drafting import _compose_system_prompt
from app.db.session import init_db, reset_engine, session_scope
from app.services.prompt_studio import (
    LiveDraftingContext,
    ensure_default_prompts,
    resolve_live_drafting_context,
)


def test_resolve_prefers_platform_drafting(tmp_path: Path) -> None:
    reset_engine()
    db = tmp_path / "prompts.sqlite"
    init_db(db)
    with session_scope(db) as session:
        ensure_default_prompts(session)
        ctx = resolve_live_drafting_context(session, platform="reddit", batch_name="manual")
        assert ctx.profile_name == "drafting_reddit"
        assert "Reddit" in ctx.drafting_body or "reddit" in ctx.drafting_body.lower()
        assert ctx.disclosure
        assert "BRAND" not in ctx.drafting_body  # brand is separate
        brand_ctx = resolve_live_drafting_context(session, platform="youtube")
        assert brand_ctx.profile_name == "drafting_youtube"
    reset_engine()


def test_compose_includes_studio_and_brief() -> None:
    ctx = LiveDraftingContext(
        drafting_body="Write like a thoughtful fan.",
        brand_body="Oldo is for deeper conversations.",
        brand_structured={"disclosure": "I'm part of the Oldo team", "product_url": "https://oldo.social"},
        run_brief_nl="Focus on anime theory threads.",
        run_brief_structured={"tone": "thoughtful", "draft_length": "2-3 sentences"},
        profile_name="drafting_reddit",
        disclosure="I'm part of the Oldo team",
    )
    system, disclosure = _compose_system_prompt(ctx)
    assert "Write like a thoughtful fan." in system
    assert "Oldo is for deeper conversations." in system
    assert "Focus on anime theory threads." in system
    assert "tone: thoughtful" in system
    assert disclosure == "I'm part of the Oldo team"
