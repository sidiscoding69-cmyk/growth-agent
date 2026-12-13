"""Seed default campaigns and four team identity placeholders."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.config.schema import AppConfig
from app.db.models import BrowserProfile, Campaign, TeamIdentity, utcnow


DEFAULT_IDENTITIES = [
    ("team_member_1", "Team Member 1"),
    ("team_member_2", "Team Member 2"),
    ("team_member_3", "Team Member 3"),
    ("team_member_4", "Team Member 4"),
]


def seed_from_config(session: Session, config: AppConfig) -> None:
    for campaign in config.campaigns:
        existing = session.get(Campaign, campaign.id)
        if existing is None:
            session.add(
                Campaign(
                    id=campaign.id,
                    name=campaign.name,
                    enabled=campaign.enabled,
                    platforms=list(campaign.platforms),
                    keywords=list(campaign.keywords),
                    topics=list(campaign.keywords),
                    priority=campaign.priority.value,
                )
            )
        else:
            existing.name = campaign.name
            existing.enabled = campaign.enabled
            existing.platforms = list(campaign.platforms)
            existing.keywords = list(campaign.keywords)
            existing.priority = campaign.priority.value
            existing.updated_at = utcnow()

    for identity_id, label in DEFAULT_IDENTITIES:
        existing = session.get(TeamIdentity, identity_id)
        if existing is None:
            identity = TeamIdentity(
                id=identity_id,
                label=label,
                owner_label=label,
                consent_confirmed=False,
                consent_scope=(
                    "Delegated operation of listed social accounts for Oldo campaign activity"
                ),
                disclosure_text="I'm part of the Oldo team",
                delegated_management_disclosed=False,
                is_enabled=False,
            )
            session.add(identity)
            session.flush()
            session.add(BrowserProfile(identity_id=identity_id))

    session.flush()
