"""Team identity / Chrome profile management API."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.config.loader import load_app_config
from app.db.models import Engagement, PlatformIdentity, TeamIdentity, utcnow
from app.db.seed import seed_from_config
from app.db.session import init_db, session_scope
from app.services.publishing_workflow import identity_usable, test_chrome_profile

router = APIRouter(tags=["identities"])


class ProfileUpdate(BaseModel):
    chrome_executable_path: str | None = None
    chrome_user_data_dir: str | None = None
    chrome_profile_directory: str | None = None


class ConsentUpdate(BaseModel):
    consent_confirmed: bool = True
    consent_scope: str | None = None
    disclosure_text: str | None = None
    delegated_management_disclosed: bool = True
    owner_label: str | None = None


class PlatformHandle(BaseModel):
    platform: str
    username: str | None = None
    handle: str | None = None
    channel_id: str | None = None


class IdentityUpdate(BaseModel):
    label: str | None = None
    owner_label: str | None = None
    disclosure_text: str | None = None
    is_enabled: bool | None = None
    profile: ProfileUpdate | None = None
    platforms: list[PlatformHandle] | None = None


def _serialize(identity: TeamIdentity, activity: dict[str, int] | None = None) -> dict[str, Any]:
    profile = identity.browser_profile
    usable, reason = identity_usable(identity)
    return {
        "id": identity.id,
        "label": identity.label,
        "owner_label": identity.owner_label,
        "consent_confirmed": identity.consent_confirmed,
        "consent_recorded_at": identity.consent_recorded_at.isoformat()
        if identity.consent_recorded_at
        else None,
        "consent_scope": identity.consent_scope,
        "consent_revoked_at": identity.consent_revoked_at.isoformat()
        if identity.consent_revoked_at
        else None,
        "disclosure_text": identity.disclosure_text,
        "delegated_management_disclosed": identity.delegated_management_disclosed,
        "is_enabled": identity.is_enabled,
        "usable": usable,
        "usable_reason": reason,
        "profile": {
            "chrome_executable_path": profile.chrome_executable_path if profile else None,
            "chrome_user_data_dir": profile.chrome_user_data_dir if profile else None,
            "chrome_profile_directory": profile.chrome_profile_directory if profile else None,
            "last_profile_tested_at": profile.last_profile_tested_at.isoformat()
            if profile and profile.last_profile_tested_at
            else None,
        },
        "platforms": [
            {
                "platform": p.platform,
                "username": p.username,
                "handle": p.handle,
                "channel_id": p.channel_id,
                "verification_status": p.verification_status,
            }
            for p in (identity.platform_accounts or [])
        ],
        "activity": activity or {"posted": 0, "opened": 0, "not_posted": 0},
    }


@router.get("/identities")
def list_identities() -> dict[str, Any]:
    init_db()
    config = load_app_config()
    with session_scope() as session:
        seed_from_config(session, config)
        rows = session.execute(
            select(TeamIdentity).options(
                selectinload(TeamIdentity.browser_profile),
                selectinload(TeamIdentity.platform_accounts),
            )
        ).scalars().all()
        out = []
        for identity in rows:
            counts = dict(
                session.execute(
                    select(Engagement.posted_status, func.count())
                    .where(Engagement.team_identity_id == identity.id)
                    .group_by(Engagement.posted_status)
                ).all()
            )
            activity = {
                "posted": int(counts.get("posted") or 0),
                "opened": int(counts.get("opened") or 0),
                "not_posted": int(counts.get("not_posted") or 0),
            }
            out.append(_serialize(identity, activity))
        return {"identities": out}


def _load_identity(session, identity_id: str) -> TeamIdentity | None:
    return session.execute(
        select(TeamIdentity)
        .where(TeamIdentity.id == identity_id)
        .options(
            selectinload(TeamIdentity.browser_profile),
            selectinload(TeamIdentity.platform_accounts),
        )
    ).scalars().first()


@router.patch("/identities/{identity_id}")
def update_identity(identity_id: str, body: IdentityUpdate) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        identity = _load_identity(session, identity_id)
        if identity is None:
            raise HTTPException(404, "Identity not found")
        if body.label is not None:
            identity.label = body.label
        if body.owner_label is not None:
            identity.owner_label = body.owner_label
        if body.disclosure_text is not None:
            identity.disclosure_text = body.disclosure_text
        if body.is_enabled is not None:
            if body.is_enabled and not identity.consent_confirmed:
                raise HTTPException(400, "Confirm consent before enabling identity")
            if body.is_enabled and identity.consent_revoked_at is not None:
                raise HTTPException(400, "Consent was revoked; re-confirm before enabling")
            identity.is_enabled = body.is_enabled
        if body.profile and identity.browser_profile:
            p = body.profile
            if p.chrome_executable_path is not None:
                identity.browser_profile.chrome_executable_path = p.chrome_executable_path
            if p.chrome_user_data_dir is not None:
                identity.browser_profile.chrome_user_data_dir = p.chrome_user_data_dir
            if p.chrome_profile_directory is not None:
                identity.browser_profile.chrome_profile_directory = p.chrome_profile_directory
        if body.platforms is not None:
            existing = {p.platform: p for p in identity.platform_accounts}
            for item in body.platforms:
                row = existing.get(item.platform)
                if row is None:
                    session.add(
                        PlatformIdentity(
                            identity_id=identity.id,
                            platform=item.platform,
                            username=item.username,
                            handle=item.handle,
                            channel_id=item.channel_id,
                        )
                    )
                else:
                    row.username = item.username
                    row.handle = item.handle
                    row.channel_id = item.channel_id
        identity.updated_at = utcnow()
        session.flush()
        identity = _load_identity(session, identity_id)
        assert identity is not None
        return _serialize(identity)


@router.post("/identities/{identity_id}/consent")
def record_consent(identity_id: str, body: ConsentUpdate) -> dict[str, Any]:
    init_db()
    config = load_app_config()
    with session_scope() as session:
        seed_from_config(session, config)
        identity = _load_identity(session, identity_id)
        if identity is None:
            raise HTTPException(404, "Identity not found")
        if body.consent_confirmed:
            identity.consent_confirmed = True
            identity.consent_recorded_at = utcnow()
            identity.consent_revoked_at = None
            identity.consent_scope = body.consent_scope or identity.consent_scope
            identity.disclosure_text = body.disclosure_text or identity.disclosure_text
            identity.delegated_management_disclosed = body.delegated_management_disclosed
            if body.owner_label:
                identity.owner_label = body.owner_label
        else:
            identity.consent_confirmed = False
            identity.consent_revoked_at = utcnow()
            identity.is_enabled = False
        identity.updated_at = utcnow()
        session.flush()
        identity = _load_identity(session, identity_id)
        assert identity is not None
        return _serialize(identity)


@router.post("/identities/{identity_id}/test-profile")
def test_profile(identity_id: str, dry_run: bool = False) -> dict[str, Any]:
    init_db()
    with session_scope() as session:
        result = test_chrome_profile(session, identity_id, dry_run=dry_run)
        if not result.ok and result.status == "identity_missing":
            raise HTTPException(404, result.message)
        return result.to_dict()
