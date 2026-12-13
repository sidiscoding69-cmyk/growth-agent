"""Manual URL intake — Reddit gate bypass via operator-supplied context."""

from __future__ import annotations

from pathlib import Path
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from app.config.loader import load_app_config
from app.db.models import Draft, Opportunity
from app.db.session import init_db, reset_engine, session_scope
from app.main import app
from app.services.manual_intake import build_intake_raw, ingest_manual_url


def test_build_reddit_intake_marks_askhistorians_prohibited() -> None:
    raw = build_intake_raw(
        platform="reddit",
        url="https://www.reddit.com/r/AskHistorians/comments/xyz/title/",
        title="Timeline debate",
        excerpt="Why do popular retellings skip competing chronologies?",
        community_name="r/AskHistorians",
    )
    assert raw["platform"] == "reddit"
    assert raw["source_adapter"] == "manual"
    assert raw["promotion_allowed"] == "prohibited"


def test_ingest_creates_opportunity_and_draft(tmp_path: Path) -> None:
    reset_engine()
    db = tmp_path / "intake.sqlite"
    config = load_app_config()
    init_db(db)
    with session_scope(db) as session:
        result = ingest_manual_url(
            session,
            config,
            platform="reddit",
            url="https://www.reddit.com/r/anime/comments/zz999/theory_thread/",
            title="Season ending theories",
            excerpt="Unreliable narrator vs production notes",
            community_name="r/anime",
            enqueue=False,
        )
        assert result.status == "ok"
        assert result.opportunity_id
        assert result.draft_id
        opp = session.get(Opportunity, result.opportunity_id)
        assert opp is not None
        assert opp.source_adapter == "manual"
        assert opp.platform == "reddit"
        draft = session.get(Draft, result.draft_id)
        assert draft is not None
        assert draft.text
    reset_engine()


def test_api_intake_endpoint(tmp_path: Path, monkeypatch) -> None:
    reset_engine()
    db = tmp_path / "api_intake.sqlite"
    init_db(db)

    @contextmanager
    def _scope():
        with session_scope(db) as session:
            yield session

    monkeypatch.setattr("app.api.routes.intake.init_db", lambda: db)
    monkeypatch.setattr("app.api.routes.intake.session_scope", _scope)

    client = TestClient(app)
    resp = client.post(
        "/api/intake",
        json={
            "platform": "reddit",
            "url": "https://www.reddit.com/r/anime/comments/api01/intake_api/",
            "title": "API intake thread",
            "excerpt": "Looking for long-form theory discussion",
            "community_name": "r/anime",
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "ok"
    assert body["opportunity_id"]
    reset_engine()


def test_reject_bad_url() -> None:
    with pytest.raises(Exception):
        build_intake_raw(platform="reddit", url="javascript:alert(1)")
