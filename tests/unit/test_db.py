"""Database bootstrap tests."""

from __future__ import annotations

from pathlib import Path

from app.config.loader import load_app_config
from app.db.models import Campaign, TeamIdentity
from app.db.seed import seed_from_config
from app.db.session import init_db, reset_engine, session_scope


def test_init_db_and_seed(tmp_path: Path) -> None:
    reset_engine()
    db = tmp_path / "test.sqlite"
    init_db(db)
    config = load_app_config()
    with session_scope(db) as session:
        seed_from_config(session, config)
        campaigns = session.query(Campaign).all()
        identities = session.query(TeamIdentity).all()
        assert len(campaigns) >= 4
        assert {i.id for i in identities} == {
            "team_member_1",
            "team_member_2",
            "team_member_3",
            "team_member_4",
        }
        assert all(not i.is_enabled for i in identities)
        assert all(not i.consent_confirmed for i in identities)
    reset_engine()
