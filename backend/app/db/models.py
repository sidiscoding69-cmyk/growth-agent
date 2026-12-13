"""SQLAlchemy models for the Growth Agent local SQLite database."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class BatchRun(Base):
    __tablename__ = "batch_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    batch_name: Mapped[str] = mapped_column(String(32), nullable=False)  # morning|afternoon|evening|manual
    status: Mapped[str] = mapped_column(String(32), default="pending")
    dry_run: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stage_timings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    adapter_statuses: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    errors: Mapped[list[Any]] = mapped_column(JSON, default=list)
    warnings: Mapped[list[Any]] = mapped_column(JSON, default=list)
    prompt_version_ids: Mapped[list[Any]] = mapped_column(JSON, default=list)
    effective_config_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    opportunities: Mapped[list[Opportunity]] = relationship(back_populates="run")
    adapter_runs: Mapped[list[AdapterRun]] = relationship(back_populates="run")
    model_calls: Mapped[list[ModelCall]] = relationship(back_populates="run")


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    objective: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    platforms: Mapped[list[Any]] = mapped_column(JSON, default=list)
    topics: Mapped[list[Any]] = mapped_column(JSON, default=list)
    keywords: Mapped[list[Any]] = mapped_column(JSON, default=list)
    include_terms: Mapped[list[Any]] = mapped_column(JSON, default=list)
    exclude_terms: Mapped[list[Any]] = mapped_column(JSON, default=list)
    priority: Mapped[str] = mapped_column(String(16), default="medium")
    freshness_days: Mapped[int] = mapped_column(Integer, default=7)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TrendBrief(Base):
    __tablename__ = "trend_briefs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    brief_date: Mapped[str] = mapped_column(String(10), nullable=False)  # YYYY-MM-DD IST
    run_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("batch_runs.id"))
    topics: Mapped[list[Any]] = mapped_column(JSON, default=list)
    evidence: Mapped[list[Any]] = mapped_column(JSON, default=list)
    research_brief: Mapped[str | None] = mapped_column(Text)
    raw_artifact_path: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Opportunity(Base):
    __tablename__ = "opportunities"
    __table_args__ = (
        UniqueConstraint("canonical_source_key", name="uq_opportunity_canonical_source"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    source_adapter: Mapped[str] = mapped_column(String(32), nullable=False)
    source_external_id: Mapped[str | None] = mapped_column(String(256))
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_source_key: Mapped[str] = mapped_column(String(512), nullable=False)
    author_display_name: Mapped[str | None] = mapped_column(String(256))
    community_name: Mapped[str | None] = mapped_column(String(256))
    title: Mapped[str | None] = mapped_column(Text)
    content_excerpt: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    campaign_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("campaigns.id"))
    evidence: Mapped[list[Any]] = mapped_column(JSON, default=list)
    source_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    relevance_score: Mapped[float] = mapped_column(Float, default=0.0)
    conversation_score: Mapped[float] = mapped_column(Float, default=0.0)
    engagement_quality_score: Mapped[float] = mapped_column(Float, default=0.0)
    promotion_suitability_score: Mapped[float] = mapped_column(Float, default=0.0)
    overall_score: Mapped[float] = mapped_column(Float, default=0.0)
    reason_selected: Mapped[str | None] = mapped_column(Text)
    recommended_action: Mapped[str] = mapped_column(String(32), default="monitor")
    draft_text: Mapped[str | None] = mapped_column(Text)
    disclosure_required: Mapped[bool] = mapped_column(Boolean, default=False)
    promotion_allowed: Mapped[str] = mapped_column(String(32), default="unknown")
    review_status: Mapped[str] = mapped_column(String(32), default="new")
    assigned_team_identity_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("team_identities.id")
    )
    duplicate_group_id: Mapped[str | None] = mapped_column(String(36))
    run_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("batch_runs.id"))
    cloud_quality_pass: Mapped[str | None] = mapped_column(String(64))
    prompt_version_ids: Mapped[list[Any]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    run: Mapped[BatchRun | None] = relationship(back_populates="opportunities")
    drafts: Mapped[list[Draft]] = relationship(back_populates="opportunity")
    evidences: Mapped[list[OpportunityEvidence]] = relationship(back_populates="opportunity")


class OpportunityEvidence(Base):
    __tablename__ = "opportunity_evidence"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    opportunity_id: Mapped[str] = mapped_column(String(36), ForeignKey("opportunities.id"))
    url: Mapped[str | None] = mapped_column(Text)
    excerpt: Mapped[str | None] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    provenance: Mapped[str | None] = mapped_column(String(64))

    opportunity: Mapped[Opportunity] = relationship(back_populates="evidences")


class CommunityRule(Base):
    __tablename__ = "community_rules"
    __table_args__ = (
        UniqueConstraint("platform", "community_name", name="uq_community_platform_name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    community_name: Mapped[str] = mapped_column(String(256), nullable=False)
    rule_excerpt: Mapped[str | None] = mapped_column(Text)
    rule_source_url: Mapped[str | None] = mapped_column(Text)
    promotion_policy: Mapped[str] = mapped_column(String(32), default="unknown")
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Draft(Base):
    __tablename__ = "drafts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    opportunity_id: Mapped[str] = mapped_column(String(36), ForeignKey("opportunities.id"))
    text: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    model_provider: Mapped[str | None] = mapped_column(String(64))
    model_name: Mapped[str | None] = mapped_column(String(128))
    disclosure_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    review_status: Mapped[str] = mapped_column(String(32), default="drafted")
    prompt_version_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    opportunity: Mapped[Opportunity] = relationship(back_populates="drafts")


class TeamIdentity(Base):
    __tablename__ = "team_identities"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    owner_label: Mapped[str | None] = mapped_column(String(128))
    consent_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consent_scope: Mapped[str | None] = mapped_column(Text)
    consent_revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    disclosure_text: Mapped[str | None] = mapped_column(Text)
    delegated_management_disclosed: Mapped[bool] = mapped_column(Boolean, default=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    browser_profile: Mapped[BrowserProfile | None] = relationship(
        back_populates="identity", uselist=False
    )
    platform_accounts: Mapped[list[PlatformIdentity]] = relationship(back_populates="identity")


class BrowserProfile(Base):
    __tablename__ = "browser_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    identity_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("team_identities.id"), unique=True
    )
    chrome_executable_path: Mapped[str | None] = mapped_column(Text)
    chrome_user_data_dir: Mapped[str | None] = mapped_column(Text)
    chrome_profile_directory: Mapped[str | None] = mapped_column(String(128))
    last_profile_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    identity: Mapped[TeamIdentity] = relationship(back_populates="browser_profile")


class PlatformIdentity(Base):
    __tablename__ = "platform_identities"
    __table_args__ = (
        UniqueConstraint("identity_id", "platform", name="uq_identity_platform"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    identity_id: Mapped[str] = mapped_column(String(64), ForeignKey("team_identities.id"))
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    username: Mapped[str | None] = mapped_column(String(256))
    handle: Mapped[str | None] = mapped_column(String(256))
    channel_id: Mapped[str | None] = mapped_column(String(256))
    verification_status: Mapped[str] = mapped_column(String(32), default="unverified")

    identity: Mapped[TeamIdentity] = relationship(back_populates="platform_accounts")


class Engagement(Base):
    __tablename__ = "engagements"
    __table_args__ = (
        UniqueConstraint("canonical_source_key", name="uq_engagement_canonical_source"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    opportunity_id: Mapped[str] = mapped_column(String(36), ForeignKey("opportunities.id"))
    team_identity_id: Mapped[str] = mapped_column(String(64), ForeignKey("team_identities.id"))
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_source_key: Mapped[str] = mapped_column(String(512), nullable=False)
    mode: Mapped[str] = mapped_column(String(32), default="assisted_manual")
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    posted_status: Mapped[str] = mapped_column(String(32), default="pending")
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    posted_url: Mapped[str | None] = mapped_column(Text)
    posted_comment_id: Mapped[str | None] = mapped_column(String(256))
    not_posted_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Outcome(Base):
    __tablename__ = "outcomes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    engagement_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("engagements.id"))
    opportunity_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("opportunities.id"))
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    signups: Mapped[int] = mapped_column(Integer, default=0)
    first_mood: Mapped[int] = mapped_column(Integer, default=0)
    interest_requests: Mapped[int] = mapped_column(Integer, default=0)
    first_chats: Mapped[int] = mapped_column(Integer, default=0)
    d7_return: Mapped[int] = mapped_column(Integer, default=0)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AdapterRun(Base):
    __tablename__ = "adapter_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("batch_runs.id"))
    adapter_name: Mapped[str] = mapped_column(String(64), nullable=False)
    adapter_version: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(32), default="pending")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result_count: Mapped[int] = mapped_column(Integer, default=0)
    output_artifact_path: Mapped[str | None] = mapped_column(Text)
    failure_details: Mapped[str | None] = mapped_column(Text)

    run: Mapped[BatchRun] = relationship(back_populates="adapter_runs")


class ModelCall(Base):
    __tablename__ = "model_calls"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("batch_runs.id"))
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    purpose: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    rate_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    estimated_cost_usd: Mapped[float | None] = mapped_column(Float)
    actual_cost_usd: Mapped[float | None] = mapped_column(Float)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    budget_reservation_id: Mapped[str | None] = mapped_column(String(36))
    status: Mapped[str] = mapped_column(String(32), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    run: Mapped[BatchRun | None] = relationship(back_populates="model_calls")


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    object_type: Mapped[str | None] = mapped_column(String(64))
    object_id: Mapped[str | None] = mapped_column(String(64))
    identity_id: Mapped[str | None] = mapped_column(String(64))
    result: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PromptProfile(Base):
    __tablename__ = "prompt_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    platform: Mapped[str | None] = mapped_column(String(32))
    campaign_scope: Mapped[str | None] = mapped_column(String(64))
    active_version_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    versions: Mapped[list[PromptVersion]] = relationship(back_populates="profile")


class PromptVersion(Base):
    __tablename__ = "prompt_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    profile_id: Mapped[str] = mapped_column(String(36), ForeignKey("prompt_profiles.id"))
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    structured_settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    change_note: Mapped[str | None] = mapped_column(Text)
    author_label: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    profile: Mapped[PromptProfile] = relationship(back_populates="versions")


class RunBrief(Base):
    __tablename__ = "run_briefs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("batch_runs.id"))
    batch_name: Mapped[str] = mapped_column(String(32), nullable=False)
    natural_language: Mapped[str | None] = mapped_column(Text)
    structured: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    effective_prompt_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PromptTestCase(Base):
    __tablename__ = "prompt_test_cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    fixture_input: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    expected_guardrails: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    last_output: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CloudSpendLedger(Base):
    """Shared cloud inference spend ledger for quality pass + Jev fallback."""

    __tablename__ = "cloud_spend_ledger"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    period_type: Mapped[str] = mapped_column(String(16), nullable=False)  # run|day|month
    period_key: Mapped[str] = mapped_column(String(64), nullable=False)
    reserved_usd: Mapped[float] = mapped_column(Float, default=0.0)
    actual_usd: Mapped[float] = mapped_column(Float, default=0.0)
    call_count: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        UniqueConstraint("period_type", "period_key", name="uq_spend_period"),
    )
