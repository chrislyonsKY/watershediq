"""Scenario-engine service layer — CRUD operations for scenario_state table.

Modeling logic (run, compare) is deferred per DL-006. Only create and get are implemented.
"""

from uuid import UUID

import structlog
from geoalchemy2.shape import from_shape, to_shape
from shapely.geometry import Polygon, shape
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from watershediq.db.models import ScenarioState, ScenarioStatus

log = structlog.get_logger()


async def create_scenario(
    db: AsyncSession,
    *,
    name: str,
    description: str | None,
    input_geometry: dict,
    parameters: dict,
) -> ScenarioState:
    """Create a new scenario in draft status.

    Args:
        db: Async database session.
        name: Human-readable scenario name.
        description: Optional description.
        input_geometry: GeoJSON Feature with Polygon geometry.
        parameters: Modeling parameters dict.

    Returns:
        The newly created ScenarioState ORM object.
    """
    geom_dict = input_geometry.get("geometry", input_geometry)
    geom = shape(geom_dict)
    if not isinstance(geom, Polygon):
        raise ValueError(f"Expected Polygon geometry, got {type(geom).__name__}")

    scenario = ScenarioState(
        name=name,
        description=description,
        input_geom=from_shape(geom, srid=4326),
        parameters=parameters or {},
        status=ScenarioStatus.draft,
    )
    db.add(scenario)
    await db.commit()
    await db.refresh(scenario)

    log.info("scenario.created", id=str(scenario.id), name=name)
    return scenario


async def get_scenario(
    db: AsyncSession,
    scenario_id: UUID,
) -> ScenarioState | None:
    """Retrieve a scenario by ID.

    Returns:
        ScenarioState ORM object or None if not found.
    """
    stmt = select(ScenarioState).where(ScenarioState.id == scenario_id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()
