"""FastAPI application — local loopback API only."""

from __future__ import annotations

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.routes import (
    campaigns,
    communities,
    dashboard,
    health,
    identities,
    intake,
    octosift_config,
    opportunities,
    prompts,
    runs,
    settings as settings_routes,
)
from app.config.loader import load_env_settings

settings = load_env_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    allowed = {"127.0.0.1", "localhost", "::1"}
    if settings.oldo_in_docker:
        allowed = allowed | {"0.0.0.0"}
    if settings.oldo_bind_host not in allowed:
        raise RuntimeError(
            "Refusing to start: bind host not allowed. "
            "Host publishes must stay on 127.0.0.1; OLDO_IN_DOCKER=1 permits 0.0.0.0 in-container only."
        )
    yield


app = FastAPI(
    title="Oldo Growth Agent",
    version=__version__,
    docs_url="/docs",
    redoc_url=None,
    lifespan=lifespan,
)

# Local dashboard only
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:3000",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api")
app.include_router(intake.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(identities.router, prefix="/api")
app.include_router(opportunities.router, prefix="/api")
app.include_router(campaigns.router, prefix="/api")
app.include_router(prompts.router, prefix="/api")
app.include_router(runs.router, prefix="/api")
app.include_router(communities.router, prefix="/api")
app.include_router(octosift_config.router, prefix="/api")
app.include_router(settings_routes.router, prefix="/api")
