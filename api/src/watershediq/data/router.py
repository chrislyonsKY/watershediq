"""Data-broker router — unified interface to external hydrologic data sources.

Abstracts NLDI, USGS Water Services, WBD, STAC catalogs, and EPA STORET behind
a consistent API with caching, retry, and format normalization.
"""

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from geoalchemy2.shape import to_shape
from sqlalchemy.ext.asyncio import AsyncSession

from watershediq.data import service as data_service
from watershediq.data.models import (
    DemTileInfo,
    DemTileResponse,
    GageObservation,
    GageResponse,
    StreamflowResponse,
    WaterQualityObservation,
    WaterQualityResponse,
)
from watershediq.db import get_session

router = APIRouter()


# ── USGS Instantaneous Values ──────────────────────────────────────


@router.get("/usgs/iv", response_model=StreamflowResponse)
async def get_instantaneous_values(
    site_nos: list[str] | None = Query(None, description="USGS site numbers"),
    bbox: str | None = Query(None, description="Bounding box: west,south,east,north"),
    comids: list[int] | None = Query(None, description="Upstream COMIDs to include gages for"),
    db: AsyncSession = Depends(get_session),
) -> StreamflowResponse:
    """Fetch current USGS instantaneous streamflow values.

    Extent-scoped: provide either site_nos, a bounding box, or upstream COMIDs.
    Results are cached with 5-minute TTL.
    """
    if not site_nos and not bbox:
        raise HTTPException(
            status_code=422,
            detail="Either site_nos or bbox must be provided",
        )

    try:
        observations, cached = await data_service.get_streamflow(
            db, site_nos=site_nos, bbox=bbox,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"USGS API error: {exc}") from exc

    return StreamflowResponse(
        gage_count=len(observations),
        observations=[
            GageObservation(
                site_no=obs["site_no"],
                site_name=obs.get("site_name", ""),
                discharge_cfs=obs.get("discharge_cfs"),
                gage_height_ft=obs.get("gage_height_ft"),
                water_temp_c=obs.get("water_temp_c"),
                observation_time=obs.get("observation_time", ""),
            )
            for obs in observations
        ],
        cached=cached,
    )


@router.get("/usgs/gages", response_model=GageResponse)
async def get_gages_in_extent(
    bbox: str = Query(..., description="Bounding box: west,south,east,north"),
    db: AsyncSession = Depends(get_session),
) -> GageResponse:
    """Return USGS gage locations within a bounding box as GeoJSON."""
    try:
        gages = await data_service.get_gages_in_bbox(db, bbox)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gage lookup error: {exc}") from exc

    features = []
    for gage in gages:
        point = to_shape(gage.geom)
        features.append({
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [point.x, point.y],
            },
            "properties": {
                "site_no": gage.site_no,
                "site_name": gage.site_name,
                "discharge_cfs": float(gage.latest_discharge_cfs) if gage.latest_discharge_cfs else None,
                "gage_height_ft": float(gage.latest_gage_height_ft) if gage.latest_gage_height_ft else None,
            },
        })

    return GageResponse(
        gage_count=len(features),
        gages={"type": "FeatureCollection", "features": features},
    )


# ── NLDI Network Data ──────────────────────────────────────────────


@router.get("/nldi/flowlines")
async def get_flowlines(
    huc8: str | None = Query(None, description="HUC8 code to fetch flowlines for"),
    comid: int | None = Query(None, description="COMID to fetch flowlines around"),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Fetch NHDPlus flowlines from NLDI and cache in PostGIS.

    Cache granularity is HUC8 — requesting any flowline triggers full HUC8 fetch.
    """
    if not huc8 and comid is None:
        raise HTTPException(
            status_code=422,
            detail="Either huc8 or comid must be provided",
        )

    try:
        if comid is not None:
            flowlines = await data_service.get_flowlines_by_comid(db, comid)
        else:
            flowlines = await data_service.get_flowlines_for_huc8(db, huc8)  # type: ignore[arg-type]
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"NLDI error: {exc}") from exc

    features = []
    for fl in flowlines:
        geom_shape = to_shape(fl.geom)
        features.append({
            "type": "Feature",
            "geometry": json.loads(json.dumps(geom_shape.__geo_interface__)),
            "properties": {
                "comid": fl.comid,
                "huc8": fl.huc8,
                "stream_name": fl.stream_name,
                "stream_order": fl.stream_order,
                "lengthkm": float(fl.lengthkm) if fl.lengthkm else None,
            },
        })

    return {
        "type": "FeatureCollection",
        "features": features,
        "metadata": {"count": len(features), "huc8": huc8},
    }


@router.get("/nldi/basin")
async def get_basin(
    comid: int = Query(..., description="COMID to fetch basin for"),
    db: AsyncSession = Depends(get_session),
) -> dict:
    """Fetch watershed basin boundary from NLDI."""
    try:
        boundary = await data_service.get_basin(db, comid)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"NLDI basin error: {exc}") from exc

    if boundary is None:
        raise HTTPException(status_code=404, detail=f"No basin found for COMID {comid}")

    geom_shape = to_shape(boundary.geom)
    return {
        "type": "Feature",
        "geometry": json.loads(json.dumps(geom_shape.__geo_interface__)),
        "properties": {
            "huc_code": boundary.huc_code,
            "huc_level": boundary.huc_level,
            "name": boundary.name,
            "area_sq_km": float(boundary.area_sq_km) if boundary.area_sq_km else None,
        },
    }


# ── STAC DEM Tiles ─────────────────────────────────────────────────


@router.get("/stac/dem", response_model=DemTileResponse)
async def get_dem_tiles(
    bbox: str = Query(..., description="Bounding box: west,south,east,north"),
    db: AsyncSession = Depends(get_session),
) -> DemTileResponse:
    """Find best-available DEM tiles for an AOI using resolution hierarchy.

    Priority: KyFromAbove 5ft → 3DEP 1m → 3DEP 1/3 arc-second.
    """
    try:
        tiles, label, resolution_m = await data_service.get_dem_tiles(db, bbox)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"STAC API error: {exc}") from exc

    return DemTileResponse(
        resolution_selected=label,
        resolution_m=resolution_m,
        tile_count=len(tiles),
        tiles=[
            DemTileInfo(
                tile_id=t["tile_id"],
                collection=t["collection"],
                resolution_m=t["resolution_m"],
                asset_href=t["asset_href"],
                bbox=t["bbox"],
            )
            for t in tiles
        ],
    )


# ── EPA Water Quality ──────────────────────────────────────────────


@router.get("/storet/results", response_model=WaterQualityResponse)
async def get_water_quality(
    bbox: str | None = Query(None, description="Bounding box"),
    huc: str | None = Query(None, description="HUC code"),
    site_id: str | None = Query(None, description="Monitoring location ID"),
    db: AsyncSession = Depends(get_session),
) -> WaterQualityResponse:
    """Fetch water quality observations from EPA STORET/WQX."""
    if not bbox and not huc and not site_id:
        raise HTTPException(
            status_code=422,
            detail="At least one of bbox, huc, or site_id must be provided",
        )

    try:
        observations, cached = await data_service.get_water_quality(
            db, bbox=bbox, huc=huc, site_id=site_id,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"STORET API error: {exc}") from exc

    return WaterQualityResponse(
        observation_count=len(observations),
        observations=[
            WaterQualityObservation(
                monitoring_location_id=obs["monitoring_location_id"],
                monitoring_location_name=obs["monitoring_location_name"],
                characteristic_name=obs["characteristic_name"],
                result_value=obs.get("result_value"),
                result_unit=obs.get("result_unit"),
                sample_date=obs["sample_date"],
                location=obs.get("location"),
            )
            for obs in observations
        ],
        cached=cached,
    )
