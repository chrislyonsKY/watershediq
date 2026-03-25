"""Scenario-engine router — hypothetical impact modeling.

Status: CRUD operational, modeling logic deferred (DL-006).
Create and get persist to PostGIS. Run and compare return 501.
"""

import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from geoalchemy2.shape import to_shape
from sqlalchemy.ext.asyncio import AsyncSession

from watershediq.db import get_session
from watershediq.db.models import ScenarioStatus as DBScenarioStatus
from watershediq.scenario import service as scenario_service
from watershediq.scenario.models import (
    ScenarioCompareResponse,
    ScenarioCreateRequest,
    ScenarioCreateResponse,
    ScenarioState,
    ScenarioStatus,
)

router = APIRouter()

_NOT_IMPLEMENTED = HTTPException(
    status_code=501,
    detail="Scenario engine modeling logic is not yet implemented. "
    "API boundary is defined — see ai-dev/decisions/DL-006-scenario-engine-deferral.md",
)


@router.post("/create", response_model=ScenarioCreateResponse, status_code=201)
async def create_scenario(
    request: ScenarioCreateRequest,
    db: AsyncSession = Depends(get_session),
) -> ScenarioCreateResponse:
    """Create a new scenario with geometry and parameters.

    Persists scenario definition to PostGIS with status='draft'.
    """
    try:
        scenario = await scenario_service.create_scenario(
            db,
            name=request.name,
            description=request.description,
            input_geometry=request.input_geometry.model_dump(),
            parameters=request.parameters,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return ScenarioCreateResponse(
        id=scenario.id,
        name=scenario.name,
        status=ScenarioStatus.DRAFT,
        created_at=scenario.created_at,
    )


@router.get("/{scenario_id}", response_model=ScenarioState)
async def get_scenario(
    scenario_id: UUID,
    db: AsyncSession = Depends(get_session),
) -> ScenarioState:
    """Retrieve scenario state and results."""
    scenario = await scenario_service.get_scenario(db, scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail="Scenario not found")

    geom_shape = to_shape(scenario.input_geom) if scenario.input_geom else None
    input_geometry = None
    if geom_shape:
        input_geometry = {
            "type": "Feature",
            "geometry": json.loads(json.dumps(geom_shape.__geo_interface__)),
            "properties": {},
        }

    return ScenarioState(
        id=scenario.id,
        name=scenario.name,
        description=scenario.description,
        status=ScenarioStatus(scenario.status.value),
        input_geometry=input_geometry,
        parameters=scenario.parameters,
        results=scenario.results,
        created_at=scenario.created_at,
        updated_at=scenario.updated_at,
    )


@router.post("/{scenario_id}/run")
async def run_scenario(scenario_id: UUID) -> None:
    """Execute scenario computation.

    NOT IMPLEMENTED — returns 501.
    """
    raise _NOT_IMPLEMENTED


@router.get("/{scenario_id}/compare", response_model=ScenarioCompareResponse)
async def compare_scenario(scenario_id: UUID) -> ScenarioCompareResponse:
    """Diff scenario results vs. baseline conditions.

    NOT IMPLEMENTED — returns 501.
    """
    raise _NOT_IMPLEMENTED
