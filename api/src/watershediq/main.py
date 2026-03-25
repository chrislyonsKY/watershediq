"""WatershedIQ API — app factory and router mounting."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from watershediq.compute.router import router as compute_router
from watershediq.db import engine
from watershediq.hydro.router import router as hydro_router
from watershediq.data.router import router as data_router
from watershediq.scenario.router import router as scenario_router

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application startup and shutdown lifecycle."""
    logger.info("watershediq.startup", version="1.0.0")
    # TODO: Initialize Redis connection
    # TODO: Run pre-seed check for top 20 watersheds
    yield
    logger.info("watershediq.shutdown")
    await engine.dispose()
    # TODO: Close Redis connection


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="WatershedIQ",
        description="Containerized watershed intelligence platform",
        version="1.0.0",
        license_info={"name": "GPL-3.0-only", "url": "https://spdx.org/licenses/GPL-3.0-only.html"},
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # Open access — no auth
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Mount module routers
    app.include_router(hydro_router, prefix="/hydro", tags=["hydro-engine"])
    app.include_router(data_router, prefix="/data", tags=["data-broker"])
    app.include_router(scenario_router, prefix="/scenario", tags=["scenario-engine"])
    app.include_router(compute_router, prefix="/compute", tags=["compute-worker"])

    @app.get("/health")
    async def health_check() -> dict[str, str]:
        """Health check endpoint for Docker Compose depends_on."""
        return {"status": "ok", "service": "api"}

    return app


app = create_app()
