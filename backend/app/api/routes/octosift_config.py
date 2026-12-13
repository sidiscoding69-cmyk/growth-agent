"""OctoSift discovery knobs editable from the Growth Agent dashboard."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.octosift_config import OctoSiftConfigError, get_config, update_config

router = APIRouter(tags=["octosift"])


class OctoSiftConfigUpdate(BaseModel):
    profile: dict[str, Any] = Field(default_factory=dict)
    subreddits: list[Any] = Field(default_factory=list)
    thresholds: dict[str, Any] | None = None
    reply_preferences: dict[str, Any] | None = None
    mode: str | None = "direct"


@router.get("/octosift/config")
def read_octosift_config() -> dict[str, Any]:
    return get_config()


@router.put("/octosift/config")
def write_octosift_config(body: OctoSiftConfigUpdate) -> dict[str, Any]:
    try:
        return update_config(body.model_dump())
    except OctoSiftConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Failed to sync OctoSift config: {exc}") from exc
