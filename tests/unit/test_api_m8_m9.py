"""API smoke tests for M8/M9 dashboard endpoints."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

from fastapi.testclient import TestClient

from app.db.session import init_db, reset_engine, session_scope
from app.main import app


def _patch_db(monkeypatch, db: Path, modules: list[str]) -> None:
    init_db(db)

    @contextmanager
    def _scope():
        with session_scope(db) as session:
            yield session

    for mod in modules:
        monkeypatch.setattr(f"{mod}.init_db", lambda: db)
        monkeypatch.setattr(f"{mod}.session_scope", _scope)


API_MODULES = [
    "app.api.routes.dashboard",
    "app.api.routes.identities",
    "app.api.routes.opportunities",
    "app.api.routes.campaigns",
    "app.api.routes.prompts",
    "app.api.routes.runs",
    "app.api.routes.communities",
    "app.api.routes.intake",
]


def test_dashboard_and_identities(tmp_path: Path, monkeypatch):
    reset_engine()
    db = tmp_path / "api_m89.sqlite"
    _patch_db(monkeypatch, db, API_MODULES)

    client = TestClient(app)
    r = client.get("/api/dashboard/today")
    assert r.status_code == 200
    body = r.json()
    assert body["auto_post_supported"] is False
    assert "funnel" in body

    ids = client.get("/api/identities")
    assert ids.status_code == 200
    assert len(ids.json()["identities"]) == 4

    settings = client.get("/api/settings")
    assert settings.status_code == 200
    assert settings.json()["publishing_mode"] == "open_and_copy"

    prompts = client.get("/api/prompts")
    assert prompts.status_code == 200
    assert len(prompts.json()["profiles"]) >= 5

    campaigns = client.get("/api/campaigns")
    assert campaigns.status_code == 200
    assert "campaigns" in campaigns.json()

    ops = client.get("/api/opportunities")
    assert ops.status_code == 200

    trends = client.get("/api/trends")
    assert trends.status_code == 200

    communities = client.get("/api/communities")
    assert communities.status_code == 200

    runs = client.get("/api/runs")
    assert runs.status_code == 200

    reset_engine()


def test_octosift_config_endpoint_readable():
    client = TestClient(app)
    octo = client.get("/api/octosift/config")
    assert octo.status_code == 200
    body = octo.json()
    assert "profile" in body
    assert "subreddits" in body
    assert "ready" in body


def test_consent_and_prompt_brief(tmp_path: Path, monkeypatch):
    reset_engine()
    db = tmp_path / "api_consent.sqlite"
    _patch_db(monkeypatch, db, API_MODULES)

    client = TestClient(app)
    assert client.get("/api/identities").status_code == 200
    consent = client.post(
        "/api/identities/team_member_1/consent",
        json={"consent_confirmed": True, "delegated_management_disclosed": True},
    )
    assert consent.status_code == 200
    assert consent.json()["consent_confirmed"] is True

    brief = client.get("/api/prompt-studio/run-brief")
    assert brief.status_code == 200
    updated = client.put(
        "/api/prompt-studio/run-brief",
        json={
            "natural_language": "Prioritize anime ending discussions today.",
            "structured": {"tone": "thoughtful", "oldo_mention": "only_when_relevant"},
        },
    )
    assert updated.status_code == 200
    assert "anime" in updated.json()["natural_language"]
    reset_engine()
