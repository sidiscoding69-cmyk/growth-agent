"""Initial schema for Oldo Growth Agent.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-09
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "batch_runs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("batch_name", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("dry_run", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("deadline_at", sa.DateTime(timezone=True)),
        sa.Column("stage_timings", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("adapter_statuses", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("errors", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("warnings", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("prompt_version_ids", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("effective_config_snapshot", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "campaigns",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("objective", sa.Text()),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("platforms", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("topics", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("keywords", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("include_terms", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("exclude_terms", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("priority", sa.String(length=16), nullable=False, server_default="medium"),
        sa.Column("freshness_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "team_identities",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("label", sa.String(length=128), nullable=False),
        sa.Column("owner_label", sa.String(length=128)),
        sa.Column("consent_confirmed", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("consent_recorded_at", sa.DateTime(timezone=True)),
        sa.Column("consent_scope", sa.Text()),
        sa.Column("consent_revoked_at", sa.DateTime(timezone=True)),
        sa.Column("disclosure_text", sa.Text()),
        sa.Column(
            "delegated_management_disclosed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "trend_briefs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("brief_date", sa.String(length=10), nullable=False),
        sa.Column("run_id", sa.String(length=36), sa.ForeignKey("batch_runs.id")),
        sa.Column("topics", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("evidence", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("research_brief", sa.Text()),
        sa.Column("raw_artifact_path", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "opportunities",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("platform", sa.String(length=32), nullable=False),
        sa.Column("source_adapter", sa.String(length=32), nullable=False),
        sa.Column("source_external_id", sa.String(length=256)),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("canonical_source_key", sa.String(length=512), nullable=False),
        sa.Column("author_display_name", sa.String(length=256)),
        sa.Column("community_name", sa.String(length=256)),
        sa.Column("title", sa.Text()),
        sa.Column("content_excerpt", sa.Text()),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("discovered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("campaign_id", sa.String(length=64), sa.ForeignKey("campaigns.id")),
        sa.Column("evidence", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("source_metadata", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("relevance_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("conversation_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("engagement_quality_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("promotion_suitability_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("overall_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("reason_selected", sa.Text()),
        sa.Column("recommended_action", sa.String(length=32), nullable=False, server_default="monitor"),
        sa.Column("draft_text", sa.Text()),
        sa.Column("disclosure_required", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("promotion_allowed", sa.String(length=32), nullable=False, server_default="unknown"),
        sa.Column("review_status", sa.String(length=32), nullable=False, server_default="new"),
        sa.Column(
            "assigned_team_identity_id",
            sa.String(length=64),
            sa.ForeignKey("team_identities.id"),
        ),
        sa.Column("duplicate_group_id", sa.String(length=36)),
        sa.Column("run_id", sa.String(length=36), sa.ForeignKey("batch_runs.id")),
        sa.Column("cloud_quality_pass", sa.String(length=64)),
        sa.Column("prompt_version_ids", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("canonical_source_key", name="uq_opportunity_canonical_source"),
    )
    op.create_table(
        "opportunity_evidence",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("opportunity_id", sa.String(length=36), sa.ForeignKey("opportunities.id")),
        sa.Column("url", sa.Text()),
        sa.Column("excerpt", sa.Text()),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("provenance", sa.String(length=64)),
    )
    op.create_table(
        "community_rules",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("platform", sa.String(length=32), nullable=False),
        sa.Column("community_name", sa.String(length=256), nullable=False),
        sa.Column("rule_excerpt", sa.Text()),
        sa.Column("rule_source_url", sa.Text()),
        sa.Column("promotion_policy", sa.String(length=32), nullable=False, server_default="unknown"),
        sa.Column("last_checked_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("platform", "community_name", name="uq_community_platform_name"),
    )
    op.create_table(
        "drafts",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("opportunity_id", sa.String(length=36), sa.ForeignKey("opportunities.id")),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("model_provider", sa.String(length=64)),
        sa.Column("model_name", sa.String(length=128)),
        sa.Column("disclosure_ok", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("review_status", sa.String(length=32), nullable=False, server_default="drafted"),
        sa.Column("prompt_version_id", sa.String(length=36)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "browser_profiles",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "identity_id",
            sa.String(length=64),
            sa.ForeignKey("team_identities.id"),
            unique=True,
        ),
        sa.Column("chrome_executable_path", sa.Text()),
        sa.Column("chrome_user_data_dir", sa.Text()),
        sa.Column("chrome_profile_directory", sa.String(length=128)),
        sa.Column("last_profile_tested_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "platform_identities",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("identity_id", sa.String(length=64), sa.ForeignKey("team_identities.id")),
        sa.Column("platform", sa.String(length=32), nullable=False),
        sa.Column("username", sa.String(length=256)),
        sa.Column("handle", sa.String(length=256)),
        sa.Column("channel_id", sa.String(length=256)),
        sa.Column(
            "verification_status",
            sa.String(length=32),
            nullable=False,
            server_default="unverified",
        ),
        sa.UniqueConstraint("identity_id", "platform", name="uq_identity_platform"),
    )
    op.create_table(
        "engagements",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("opportunity_id", sa.String(length=36), sa.ForeignKey("opportunities.id")),
        sa.Column("team_identity_id", sa.String(length=64), sa.ForeignKey("team_identities.id")),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("canonical_source_key", sa.String(length=512), nullable=False),
        sa.Column("mode", sa.String(length=32), nullable=False, server_default="assisted_manual"),
        sa.Column("opened_at", sa.DateTime(timezone=True)),
        sa.Column("posted_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("posted_at", sa.DateTime(timezone=True)),
        sa.Column("posted_url", sa.Text()),
        sa.Column("posted_comment_id", sa.String(length=256)),
        sa.Column("not_posted_reason", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("canonical_source_key", name="uq_engagement_canonical_source"),
    )
    op.create_table(
        "outcomes",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("engagement_id", sa.String(length=36), sa.ForeignKey("engagements.id")),
        sa.Column("opportunity_id", sa.String(length=36), sa.ForeignKey("opportunities.id")),
        sa.Column("clicks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("signups", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("first_mood", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("interest_requests", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("first_chats", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("d7_return", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("metadata_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "adapter_runs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("run_id", sa.String(length=36), sa.ForeignKey("batch_runs.id")),
        sa.Column("adapter_name", sa.String(length=64), nullable=False),
        sa.Column("adapter_version", sa.String(length=128)),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("result_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_artifact_path", sa.Text()),
        sa.Column("failure_details", sa.Text()),
    )
    op.create_table(
        "model_calls",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("run_id", sa.String(length=36), sa.ForeignKey("batch_runs.id")),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("purpose", sa.String(length=64), nullable=False),
        sa.Column("prompt_tokens", sa.Integer()),
        sa.Column("completion_tokens", sa.Integer()),
        sa.Column("rate_snapshot", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("estimated_cost_usd", sa.Float()),
        sa.Column("actual_cost_usd", sa.Float()),
        sa.Column("latency_ms", sa.Integer()),
        sa.Column("budget_reservation_id", sa.String(length=36)),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("object_type", sa.String(length=64)),
        sa.Column("object_id", sa.String(length=64)),
        sa.Column("identity_id", sa.String(length=64)),
        sa.Column("result", sa.String(length=64)),
        sa.Column("details", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "prompt_profiles",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=128), nullable=False, unique=True),
        sa.Column("stage", sa.String(length=64), nullable=False),
        sa.Column("platform", sa.String(length=32)),
        sa.Column("campaign_scope", sa.String(length=64)),
        sa.Column("active_version_id", sa.String(length=36)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "prompt_versions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("profile_id", sa.String(length=36), sa.ForeignKey("prompt_profiles.id")),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("structured_settings", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("change_note", sa.Text()),
        sa.Column("author_label", sa.String(length=128)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "run_briefs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("run_id", sa.String(length=36), sa.ForeignKey("batch_runs.id")),
        sa.Column("batch_name", sa.String(length=32), nullable=False),
        sa.Column("natural_language", sa.Text()),
        sa.Column("structured", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("effective_prompt_snapshot", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "prompt_test_cases",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("fixture_input", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("expected_guardrails", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("last_output", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "cloud_spend_ledger",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("period_type", sa.String(length=16), nullable=False),
        sa.Column("period_key", sa.String(length=64), nullable=False),
        sa.Column("reserved_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("actual_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("call_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("period_type", "period_key", name="uq_spend_period"),
    )


def downgrade() -> None:
    for table in [
        "cloud_spend_ledger",
        "prompt_test_cases",
        "run_briefs",
        "prompt_versions",
        "prompt_profiles",
        "audit_events",
        "model_calls",
        "adapter_runs",
        "outcomes",
        "engagements",
        "platform_identities",
        "browser_profiles",
        "drafts",
        "community_rules",
        "opportunity_evidence",
        "opportunities",
        "trend_briefs",
        "team_identities",
        "campaigns",
        "batch_runs",
    ]:
        op.drop_table(table)
