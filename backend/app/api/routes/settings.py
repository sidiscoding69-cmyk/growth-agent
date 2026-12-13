"""Settings / system status for the local dashboard."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app import __version__
from app.config.loader import load_app_config, load_env_settings
from app.publishing import AUTO_POST_SUPPORTED
from app.services.doctor import run_doctor

router = APIRouter(tags=["settings"])


@router.get("/settings")
def get_settings() -> dict[str, Any]:
    config = load_app_config()
    settings = load_env_settings()
    doctor = run_doctor().to_dict()
    integ = config.integrations
    return {
        "version": __version__,
        "bind_host": settings.oldo_bind_host,
        "in_docker": settings.oldo_in_docker,
        "auto_post_supported": AUTO_POST_SUPPORTED,
        "publishing_mode": config.publishing.mode,
        "budgets": {
            "run_usd": config.models.cloud_quality.max_spend_usd_per_run,
            "day_usd": config.models.cloud_quality.max_spend_usd_per_day,
            "month_usd": config.models.cloud_quality.max_spend_usd_per_month,
        },
        "schedule": {
            "enabled": config.schedule.enabled,
            "times": config.schedule.times,
            "timezone": config.app.timezone,
        },
        "adapters": {
            "openmagpie": {"enabled": integ.openmagpie.enabled},
            "last30days": {"enabled": integ.last30days.enabled},
            "jev_social": {"enabled": integ.jev_social.enabled, "read_only": integ.jev_social.read_only},
            "octosift": {
                "enabled": integ.octosift.enabled,
                "live_collection_enabled": integ.octosift.live_collection_enabled,
            },
            "youtube_data_api": {
                "enabled": integ.youtube_data_api.enabled,
                "discovery_only": integ.youtube_data_api.discovery_only,
            },
        },
        "reddit": {
            "live_collection_enabled": config.reddit.live_collection_enabled,
            "manual_url_intake_enabled": config.reddit.manual_url_intake_enabled,
            "block_reason": config.reddit.block_reason,
        },
        "doctor": doctor,
        "themes": {
            "light": {"bg": "#ffffff", "accent": "#FF4500"},
            "dark": {"bg": "#0a0a0a", "accent": "#39FF14"},
        },
    }
