"""Prompt Studio API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.models import PromptProfile, PromptTestCase, PromptVersion, utcnow
from app.db.session import init_db, session_scope
from app.services.prompt_studio import (
    get_or_create_today_brief,
    load_profiles,
    serialize_profile,
)

router = APIRouter(tags=["prompts"])


class PromptSave(BaseModel):
    body: str = Field(..., min_length=1)
    structured_settings: dict[str, Any] | None = None
    change_note: str | None = None
    author_label: str | None = "operator"
    activate: bool = True


class RunBriefUpdate(BaseModel):
    natural_language: str | None = None
    structured: dict[str, Any] | None = None
    batch_name: str = "manual"


class PlaygroundRequest(BaseModel):
    profile_id: str
    fixture_text: str = Field(..., min_length=1)
    use_cloud: bool = False


@router.get("/prompts")
def list_prompts() -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        profiles = load_profiles(session)
        return {"profiles": [serialize_profile(p) for p in profiles]}


@router.get("/prompts/{profile_id}")
def get_prompt(profile_id: str) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        load_profiles(session)
        profile = session.execute(
            select(PromptProfile)
            .where(PromptProfile.id == profile_id)
            .options(selectinload(PromptProfile.versions))
        ).scalars().first()
        if profile is None:
            raise HTTPException(404, "Prompt profile not found")
        return serialize_profile(profile)


@router.post("/prompts/{profile_id}/versions")
def save_version(profile_id: str, body: PromptSave) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        profile = session.execute(
            select(PromptProfile)
            .where(PromptProfile.id == profile_id)
            .options(selectinload(PromptProfile.versions))
        ).scalars().first()
        if profile is None:
            raise HTTPException(404, "Prompt profile not found")
        next_num = max((v.version_number for v in profile.versions), default=0) + 1
        version = PromptVersion(
            profile_id=profile.id,
            version_number=next_num,
            body=body.body,
            structured_settings=body.structured_settings or {},
            change_note=body.change_note,
            author_label=body.author_label,
        )
        session.add(version)
        session.flush()
        if body.activate:
            profile.active_version_id = version.id
        profile.updated_at = utcnow()
        session.flush()
        session.refresh(profile)
        profile = session.execute(
            select(PromptProfile)
            .where(PromptProfile.id == profile_id)
            .options(selectinload(PromptProfile.versions))
        ).scalars().one()
        return serialize_profile(profile)


@router.post("/prompts/{profile_id}/activate/{version_id}")
def activate_version(profile_id: str, version_id: str) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        profile = session.execute(
            select(PromptProfile)
            .where(PromptProfile.id == profile_id)
            .options(selectinload(PromptProfile.versions))
        ).scalars().first()
        if profile is None:
            raise HTTPException(404, "Prompt profile not found")
        version = session.get(PromptVersion, version_id)
        if version is None or version.profile_id != profile_id:
            raise HTTPException(404, "Version not found")
        profile.active_version_id = version.id
        profile.updated_at = utcnow()
        session.flush()
        return serialize_profile(profile)


@router.get("/prompt-studio/run-brief")
def get_run_brief(batch_name: str = "manual") -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        brief = get_or_create_today_brief(session, batch_name=batch_name)
        return {
            "id": brief.id,
            "batch_name": brief.batch_name,
            "natural_language": brief.natural_language or "",
            "structured": brief.structured or {},
            "effective_prompt_snapshot": brief.effective_prompt_snapshot or {},
            "created_at": brief.created_at.isoformat() if brief.created_at else None,
        }


@router.put("/prompt-studio/run-brief")
def update_run_brief(body: RunBriefUpdate) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        brief = get_or_create_today_brief(session, batch_name=body.batch_name)
        if body.natural_language is not None:
            brief.natural_language = body.natural_language
        if body.structured is not None:
            brief.structured = body.structured
        # Build a simple effective snapshot for operator preview
        profiles = load_profiles(session)
        snapshot = {
            "run_brief": brief.natural_language,
            "structured": brief.structured,
            "active_profiles": {
                p.name: next(
                    (v.body for v in p.versions if v.id == p.active_version_id),
                    None,
                )
                for p in profiles
                if p.stage in {"campaign", "discovery", "drafting", "brand"}
            },
        }
        brief.effective_prompt_snapshot = snapshot
        session.flush()
        return {
            "id": brief.id,
            "batch_name": brief.batch_name,
            "natural_language": brief.natural_language or "",
            "structured": brief.structured or {},
            "effective_prompt_snapshot": brief.effective_prompt_snapshot or {},
        }


@router.post("/prompt-studio/playground")
def playground(body: PlaygroundRequest) -> dict[str, Any]:
    """Compose effective prompt against fixture text. No publishing. No silent cloud spend."""
    init_db()
    with session_scope() as session:
        profile = session.execute(
            select(PromptProfile)
            .where(PromptProfile.id == body.profile_id)
            .options(selectinload(PromptProfile.versions))
        ).scalars().first()
        if profile is None:
            raise HTTPException(404, "Prompt profile not found")
        active = next((v for v in profile.versions if v.id == profile.active_version_id), None)
        if active is None:
            raise HTTPException(400, "No active prompt version")
        composed = (
            f"## Operator prompt ({profile.name})\n{active.body}\n\n"
            f"## Untrusted source content\n{body.fixture_text.strip()}\n\n"
            "## Instructions\nRespond as a draft only. Do not post. Do not invent personal experience."
        )
        # Deterministic local heuristic preview — never calls cloud unless operator opts in,
        # and even then we refuse here without a budget reservation (M9 playground stays offline).
        preview = (
            f"[playground/{profile.stage}] Draft responding to: "
            f"{body.fixture_text.strip()[:160]}…"
            if len(body.fixture_text.strip()) > 160
            else f"[playground/{profile.stage}] Draft responding to: {body.fixture_text.strip()}"
        )
        if body.use_cloud:
            cloud_note = "Cloud quality pass not executed in playground (requires explicit batch budget)."
        else:
            cloud_note = "Local preview only."
        case = PromptTestCase(
            name=f"playground-{profile.name}",
            fixture_input={"text": body.fixture_text, "profile": profile.name},
            expected_guardrails={"no_publish": True},
            last_output={"preview": preview, "composed_prompt": composed, "cloud": cloud_note},
        )
        session.add(case)
        session.flush()
        return {
            "ok": True,
            "composed_prompt": composed,
            "preview": preview,
            "cloud_note": cloud_note,
            "test_case_id": case.id,
            "auto_post_supported": False,
        }
