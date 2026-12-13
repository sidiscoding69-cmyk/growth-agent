"""Open & Copy / Mark Posted workflow. Never auto-posts."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AuditEvent,
    Engagement,
    Opportunity,
    TeamIdentity,
    utcnow,
)
from app.publishing import AUTO_POST_SUPPORTED
from app.publishing.chrome_launcher import ChromeLaunchRequest, launch_chrome
from app.publishing.clipboard import copy_text
from app.publishing.url_validator import UrlValidationError, validate_publish_url

assert AUTO_POST_SUPPORTED is False


@dataclass
class WorkflowResult:
    ok: bool
    status: str
    message: str
    details: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "status": self.status,
            "message": self.message,
            "details": self.details or {},
        }


def _audit(
    session: Session,
    *,
    action: str,
    object_type: str | None = None,
    object_id: str | None = None,
    identity_id: str | None = None,
    result: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    session.add(
        AuditEvent(
            id=str(uuid.uuid4()),
            action=action,
            object_type=object_type,
            object_id=object_id,
            identity_id=identity_id,
            result=result,
            details=details or {},
        )
    )


def identity_usable(identity: TeamIdentity) -> tuple[bool, str]:
    if identity.consent_revoked_at is not None:
        return False, "Identity consent has been revoked"
    if not identity.consent_confirmed:
        return False, "Owner consent not confirmed"
    if not identity.is_enabled:
        return False, "Identity is disabled"
    profile = identity.browser_profile
    if profile is None:
        return False, "No browser profile configured"
    if not profile.chrome_executable_path or not profile.chrome_user_data_dir:
        return False, "Chrome executable or user-data dir missing"
    if not profile.chrome_profile_directory:
        return False, "Chrome profile directory missing"
    return True, "ok"


def thread_already_claimed(
    session: Session,
    *,
    canonical_source_key: str,
    exclude_engagement_id: str | None = None,
) -> Engagement | None:
    stmt = select(Engagement).where(Engagement.canonical_source_key == canonical_source_key)
    rows = list(session.execute(stmt).scalars().all())
    for row in rows:
        if exclude_engagement_id and row.id == exclude_engagement_id:
            continue
        if row.posted_status in {"posted", "opened", "pending"}:
            return row
    return None


def approve_draft(session: Session, opportunity_id: str) -> WorkflowResult:
    opp = session.get(Opportunity, opportunity_id)
    if opp is None:
        return WorkflowResult(False, "not_found", "Opportunity not found")
    if not (opp.draft_text or "").strip():
        return WorkflowResult(False, "no_draft", "Opportunity has no draft text")
    if opp.review_status == "rejected":
        return WorkflowResult(False, "rejected", "Rejected opportunity cannot be approved")
    opp.review_status = "approved"
    opp.updated_at = utcnow()
    _audit(
        session,
        action="approve_draft",
        object_type="opportunity",
        object_id=opp.id,
        result="ok",
    )
    session.flush()
    return WorkflowResult(True, "approved", "Draft approved")


def open_and_copy(
    session: Session,
    *,
    opportunity_id: str,
    identity_id: str,
    dry_run: bool = False,
) -> WorkflowResult:
    if AUTO_POST_SUPPORTED:
        raise RuntimeError("Auto-post must remain disabled")

    opp = session.get(Opportunity, opportunity_id)
    if opp is None:
        return WorkflowResult(False, "not_found", "Opportunity not found")
    if opp.review_status != "approved":
        return WorkflowResult(
            False,
            "not_approved",
            "Approve the draft before Open & Copy",
        )
    draft = (opp.draft_text or "").strip()
    if not draft:
        return WorkflowResult(False, "no_draft", "No draft text to copy")

    identity = session.get(TeamIdentity, identity_id)
    if identity is None:
        return WorkflowResult(False, "identity_missing", "Team identity not found")
    usable, reason = identity_usable(identity)
    if not usable:
        return WorkflowResult(False, "identity_unusable", reason)

    claimed = thread_already_claimed(session, canonical_source_key=opp.canonical_source_key)
    if claimed is not None and claimed.team_identity_id != identity_id:
        return WorkflowResult(
            False,
            "thread_claimed",
            f"Another identity already engaged this thread ({claimed.team_identity_id})",
            details={"engagement_id": claimed.id},
        )

    try:
        validate_publish_url(opp.source_url)
    except UrlValidationError as exc:
        return WorkflowResult(False, "bad_url", str(exc))

    profile = identity.browser_profile
    assert profile is not None
    launch = launch_chrome(
        ChromeLaunchRequest(
            chrome_executable=Path(profile.chrome_executable_path or ""),
            user_data_dir=Path(profile.chrome_user_data_dir or ""),
            profile_directory=profile.chrome_profile_directory or "",
            url=opp.source_url,
        ),
        dry_run=dry_run,
    )
    if not launch.ok:
        _audit(
            session,
            action="open_and_copy",
            object_type="opportunity",
            object_id=opp.id,
            identity_id=identity_id,
            result="chrome_failed",
            details={"error": launch.error},
        )
        return WorkflowResult(False, "chrome_failed", launch.error or "Chrome launch failed")

    if dry_run:
        clip_ok = True
        clip_error = None
    else:
        clip = copy_text(draft)
        clip_ok = clip.ok
        clip_error = clip.error
    if not clip_ok:
        _audit(
            session,
            action="open_and_copy",
            object_type="opportunity",
            object_id=opp.id,
            identity_id=identity_id,
            result="clipboard_failed",
            details={"error": clip_error, "chrome_ok": True},
        )
        return WorkflowResult(
            False,
            "clipboard_failed",
            clip_error or "Clipboard copy failed",
            details={"chrome_ok": True, "argv": launch.argv},
        )

    engagement = claimed
    if engagement is None:
        engagement = Engagement(
            id=str(uuid.uuid4()),
            opportunity_id=opp.id,
            team_identity_id=identity_id,
            source_url=opp.source_url,
            canonical_source_key=opp.canonical_source_key,
            mode="assisted_manual",
            opened_at=utcnow(),
            posted_status="opened",
        )
        session.add(engagement)
    else:
        engagement.opened_at = utcnow()
        engagement.posted_status = "opened"

    opp.assigned_team_identity_id = identity_id
    opp.review_status = "opened"
    opp.updated_at = utcnow()
    _audit(
        session,
        action="open_and_copy",
        object_type="opportunity",
        object_id=opp.id,
        identity_id=identity_id,
        result="ok",
        details={
            "dry_run": dry_run,
            "chrome_pid": launch.pid,
            "auto_post": False,
        },
    )
    session.flush()
    return WorkflowResult(
        True,
        "opened",
        "Chrome opened and draft copied. Post manually, then Mark Posted.",
        details={
            "engagement_id": engagement.id,
            "chrome_pid": launch.pid,
            "dry_run": dry_run,
            "auto_post_supported": False,
        },
    )


def mark_posted(
    session: Session,
    *,
    opportunity_id: str,
    identity_id: str | None = None,
    posted_url: str | None = None,
    posted_comment_id: str | None = None,
) -> WorkflowResult:
    opp = session.get(Opportunity, opportunity_id)
    if opp is None:
        return WorkflowResult(False, "not_found", "Opportunity not found")
    stmt = select(Engagement).where(Engagement.opportunity_id == opportunity_id)
    engagement = session.execute(stmt).scalars().first()
    if engagement is None:
        return WorkflowResult(
            False,
            "not_opened",
            "Open & Copy first so an engagement record exists",
        )
    if identity_id and engagement.team_identity_id != identity_id:
        return WorkflowResult(False, "identity_mismatch", "Identity does not match engagement")

    engagement.posted_status = "posted"
    engagement.posted_at = utcnow()
    engagement.posted_url = posted_url
    engagement.posted_comment_id = posted_comment_id
    opp.review_status = "posted"
    opp.updated_at = utcnow()
    _audit(
        session,
        action="mark_posted",
        object_type="opportunity",
        object_id=opp.id,
        identity_id=engagement.team_identity_id,
        result="ok",
        details={"posted_url": posted_url, "posted_comment_id": posted_comment_id},
    )
    session.flush()
    return WorkflowResult(True, "posted", "Marked as manually posted", details={"engagement_id": engagement.id})


def mark_not_posted(
    session: Session,
    *,
    opportunity_id: str,
    reason: str,
) -> WorkflowResult:
    opp = session.get(Opportunity, opportunity_id)
    if opp is None:
        return WorkflowResult(False, "not_found", "Opportunity not found")
    stmt = select(Engagement).where(Engagement.opportunity_id == opportunity_id)
    engagement = session.execute(stmt).scalars().first()
    if engagement is None:
        engagement = Engagement(
            id=str(uuid.uuid4()),
            opportunity_id=opp.id,
            team_identity_id=opp.assigned_team_identity_id or "team_member_1",
            source_url=opp.source_url,
            canonical_source_key=opp.canonical_source_key,
            mode="assisted_manual",
            posted_status="not_posted",
            not_posted_reason=reason,
        )
        session.add(engagement)
    else:
        engagement.posted_status = "not_posted"
        engagement.not_posted_reason = reason
    opp.review_status = "not_posted"
    opp.updated_at = utcnow()
    _audit(
        session,
        action="not_posted",
        object_type="opportunity",
        object_id=opp.id,
        identity_id=engagement.team_identity_id,
        result="ok",
        details={"reason": reason},
    )
    session.flush()
    return WorkflowResult(True, "not_posted", "Recorded as not posted", details={"reason": reason})


def test_chrome_profile(session: Session, identity_id: str, *, dry_run: bool = False) -> WorkflowResult:
    identity = session.get(TeamIdentity, identity_id)
    if identity is None:
        return WorkflowResult(False, "identity_missing", "Team identity not found")
    profile = identity.browser_profile
    if profile is None:
        return WorkflowResult(False, "no_profile", "No browser profile row")
    if not profile.chrome_executable_path or not profile.chrome_user_data_dir or not profile.chrome_profile_directory:
        return WorkflowResult(False, "incomplete", "Configure Chrome paths first")

    launch = launch_chrome(
        ChromeLaunchRequest(
            chrome_executable=Path(profile.chrome_executable_path),
            user_data_dir=Path(profile.chrome_user_data_dir),
            profile_directory=profile.chrome_profile_directory,
            url="https://www.youtube.com/",
        ),
        dry_run=dry_run,
    )
    if not launch.ok:
        _audit(
            session,
            action="test_profile",
            object_type="team_identity",
            object_id=identity_id,
            identity_id=identity_id,
            result="failed",
            details={"error": launch.error},
        )
        return WorkflowResult(False, "chrome_failed", launch.error or "Launch failed")

    profile.last_profile_tested_at = utcnow()
    _audit(
        session,
        action="test_profile",
        object_type="team_identity",
        object_id=identity_id,
        identity_id=identity_id,
        result="ok",
        details={"dry_run": dry_run, "pid": launch.pid},
    )
    session.flush()
    return WorkflowResult(
        True,
        "tested",
        "Opened YouTube in the configured Chrome profile. Confirm the signed-in account manually.",
        details={"pid": launch.pid, "dry_run": dry_run},
    )
