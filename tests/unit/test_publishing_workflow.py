"""Open & Copy workflow tests — never auto-posts."""

from __future__ import annotations

from pathlib import Path

from app.db.models import Opportunity, TeamIdentity
from app.db.session import init_db, reset_engine, session_scope
from app.publishing import AUTO_POST_SUPPORTED
from app.services.publishing_workflow import (
    approve_draft,
    mark_not_posted,
    mark_posted,
    open_and_copy,
)


def test_auto_post_disabled():
    assert AUTO_POST_SUPPORTED is False


def test_approve_and_open_and_copy_dry_run(tmp_path: Path, monkeypatch):
    reset_engine()
    db = tmp_path / "publish.sqlite"
    monkeypatch.setattr("app.db.session.db_path", lambda: db)
    monkeypatch.setattr("app.paths.db_path", lambda: db)

    init_db(db)
    with session_scope(db) as session:
        from app.config.loader import load_app_config
        from app.db.seed import seed_from_config

        seed_from_config(session, load_app_config())
        opp = Opportunity(
            platform="youtube",
            source_adapter="fixture",
            source_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            canonical_source_key="youtube:test_open_copy_1",
            title="Test thread",
            content_excerpt="Interesting discussion",
            draft_text="Thoughtful reply about the point raised.",
            review_status="drafted",
            overall_score=0.9,
        )
        session.add(opp)
        session.flush()
        opp_id = opp.id

        identity = session.get(TeamIdentity, "team_member_1")
        assert identity is not None
        identity.consent_confirmed = True
        identity.is_enabled = True
        identity.delegated_management_disclosed = True
        profile = identity.browser_profile
        assert profile is not None
        chrome = tmp_path / "chrome.exe"
        chrome.write_text("fake")
        data_dir = tmp_path / "chrome-data"
        data_dir.mkdir()
        profile.chrome_executable_path = str(chrome)
        profile.chrome_user_data_dir = str(data_dir)
        profile.chrome_profile_directory = "Default"

        approved = approve_draft(session, opp_id)
        assert approved.ok
        assert approved.status == "approved"

        opened = open_and_copy(
            session,
            opportunity_id=opp_id,
            identity_id="team_member_1",
            dry_run=True,
        )
        assert opened.ok
        assert opened.status == "opened"
        assert opened.details.get("auto_post_supported") is False

        posted = mark_posted(session, opportunity_id=opp_id, posted_url="https://example.com/c/1")
        assert posted.ok
        assert posted.status == "posted"
    reset_engine()


def test_open_requires_approval(tmp_path: Path, monkeypatch):
    reset_engine()
    db = tmp_path / "publish2.sqlite"
    init_db(db)
    with session_scope(db) as session:
        from app.config.loader import load_app_config
        from app.db.seed import seed_from_config

        seed_from_config(session, load_app_config())
        opp = Opportunity(
            platform="reddit",
            source_adapter="manual",
            source_url="https://www.reddit.com/r/test/comments/abc/title/",
            canonical_source_key="reddit:test_not_approved",
            draft_text="Hello",
            review_status="drafted",
        )
        session.add(opp)
        session.flush()
        identity = session.get(TeamIdentity, "team_member_1")
        identity.consent_confirmed = True
        identity.is_enabled = True
        profile = identity.browser_profile
        profile.chrome_executable_path = "C:/Chrome/chrome.exe"
        profile.chrome_user_data_dir = "C:/ChromeData"
        profile.chrome_profile_directory = "Default"

        result = open_and_copy(
            session,
            opportunity_id=opp.id,
            identity_id="team_member_1",
            dry_run=True,
        )
        assert not result.ok
        assert result.status == "not_approved"
    reset_engine()


def test_not_posted_records_reason(tmp_path: Path):
    reset_engine()
    db = tmp_path / "publish3.sqlite"
    init_db(db)
    with session_scope(db) as session:
        from app.config.loader import load_app_config
        from app.db.seed import seed_from_config

        seed_from_config(session, load_app_config())
        opp = Opportunity(
            platform="youtube",
            source_adapter="fixture",
            source_url="https://www.youtube.com/watch?v=aaaaaaaaaaa",
            canonical_source_key="youtube:test_not_posted",
            draft_text="Draft",
            review_status="approved",
            assigned_team_identity_id="team_member_1",
        )
        session.add(opp)
        session.flush()
        result = mark_not_posted(session, opportunity_id=opp.id, reason="rules_unclear")
        assert result.ok
        assert result.status == "not_posted"
    reset_engine()
