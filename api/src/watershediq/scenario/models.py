"""Scenario-engine Pydantic models — schemas for hypothetical impact modeling.

These schemas define the API contract. Modeling logic is deferred (DL-006).
"""

from datetime import datetime
from enum import Enum
from uuid import UUID

from geojson_pydantic import Feature, MultiPolygon, Polygon
from pydantic import BaseModel, Field


class ScenarioStatus(str, Enum):
    """Lifecycle states for a scenario."""

    DRAFT = "draft"
    RUNNING = "running"
    COMPLETE = "complete"
    FAILED = "failed"


class ScenarioCreateRequest(BaseModel):
    """Request to create a new hypothetical scenario."""

    name: str = Field(..., max_length=255)
    description: str | None = None
    input_geometry: Feature[Polygon, dict] = Field(
        ..., description="AOI polygon defining the scenario extent (EPSG:4326)"
    )
    parameters: dict = Field(
        default_factory=dict,
        description="Modeling parameters (schema TBD — will be defined when use case crystallizes)",
    )


class ScenarioCreateResponse(BaseModel):
    """Response after scenario creation."""

    id: UUID
    name: str
    status: ScenarioStatus = ScenarioStatus.DRAFT
    created_at: datetime


class ScenarioState(BaseModel):
    """Full scenario state including results if complete."""

    id: UUID
    name: str
    description: str | None
    status: ScenarioStatus
    input_geometry: Feature[Polygon, dict]
    parameters: dict
    results: dict | None = Field(None, description="Computation results (schema TBD)")
    created_at: datetime
    updated_at: datetime


class ScenarioCompareResponse(BaseModel):
    """Comparison between scenario results and baseline conditions."""

    scenario_id: UUID
    baseline_summary: dict = Field(..., description="Baseline conditions (schema TBD)")
    scenario_summary: dict = Field(..., description="Scenario results (schema TBD)")
    delta: dict = Field(..., description="Difference metrics (schema TBD)")
