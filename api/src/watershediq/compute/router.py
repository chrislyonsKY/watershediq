"""Compute router — submit DEM delineation jobs and poll status.

Tasks execute in the Celery compute-worker container.
The API returns a task ID immediately; the frontend polls for status.
"""

from celery.result import AsyncResult
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from watershediq.compute.celery_client import celery_app

router = APIRouter()


# ── Request/Response Models ─────────────────────────────────────────


class DelineateRequest(BaseModel):
    """Request to delineate a watershed from a pour point."""

    longitude: float = Field(..., ge=-180, le=180, description="Pour point longitude (EPSG:4326)")
    latitude: float = Field(..., ge=-90, le=90, description="Pour point latitude (EPSG:4326)")
    tile_hrefs: list[str] = Field(
        ..., min_length=1, description="COG DEM asset URLs from STAC"
    )
    resolution_m: float = Field(..., gt=0, description="DEM resolution in meters")
    engine: str = Field("pysheds", pattern="^(pysheds|whiteboxtools)$")


class TaskSubmitResponse(BaseModel):
    """Response after submitting a compute task."""

    task_id: str
    status: str = "queued"


class TaskStatusResponse(BaseModel):
    """Response for task status polling."""

    task_id: str
    status: str
    result: dict | None = None
    error: str | None = None


# ── Endpoints ───────────────────────────────────────────────────────


@router.post("/delineate", response_model=TaskSubmitResponse)
async def delineate(request: DelineateRequest) -> TaskSubmitResponse:
    """Submit a watershed delineation task to the compute worker.

    Returns immediately with a task_id for status polling.
    """
    task = celery_app.send_task(
        "tasks.delineation.delineate_watershed",
        kwargs={
            "pour_point_lon": request.longitude,
            "pour_point_lat": request.latitude,
            "dem_tile_hrefs": request.tile_hrefs,
            "resolution_m": request.resolution_m,
            "engine": request.engine,
        },
    )
    return TaskSubmitResponse(task_id=task.id, status="queued")


@router.get("/status/{task_id}", response_model=TaskStatusResponse)
async def task_status(task_id: str) -> TaskStatusResponse:
    """Poll the status of a compute task."""
    result = AsyncResult(task_id, app=celery_app)

    if result.ready():
        if result.successful():
            return TaskStatusResponse(
                task_id=task_id,
                status="complete",
                result=result.get(),
            )
        return TaskStatusResponse(
            task_id=task_id,
            status="failed",
            error=str(result.result),
        )

    return TaskStatusResponse(
        task_id=task_id,
        status=result.state.lower() if result.state else "pending",
    )
