"""Health and doctor endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app import __version__
from app.services.doctor import run_doctor

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "version": __version__,
        "service": "oldo-growth-agent",
        "bind": "loopback-only",
    }


@router.get("/doctor")
def doctor() -> dict:
    return run_doctor().to_dict()
