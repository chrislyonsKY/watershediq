"""Hydro-engine router — HUC operations, network tracing, pour point snapping, overlay.

Ports every operation from the watershedtools R package plus network-aware extensions.
"""

import json

from fastapi import APIRouter, Depends, HTTPException
from geoalchemy2.shape import to_shape
from sqlalchemy.ext.asyncio import AsyncSession

from watershediq.db import get_session
from watershediq.hydro import service as hydro_service
from watershediq.hydro.models import (
    HucValidationRequest,
    HucValidationResponse,
    HucValidationResult,
    OverlayRequest,
    OverlayResponse,
    OverlayResult,
    SnapRequest,
    SnapResponse,
    TraceRequest,
    TraceResponse,
    WatershedResponse,
)

router = APIRouter()


# ── HUC Operations (pure logic, no DB) ──────────────────────────────


@router.post("/huc/validate", response_model=HucValidationResponse)
async def validate_huc(request: HucValidationRequest) -> HucValidationResponse:
    """Validate HUC code format and existence. Equivalent to watershedtools::validate_huc()."""
    results: list[HucValidationResult] = []
    for huc_code in request.huc_codes:
        valid, level, error = hydro_service.validate_huc(huc_code)
        results.append(HucValidationResult(huc=huc_code, valid=valid, level=level, error=error))
    return HucValidationResponse(results=results)


@router.get("/huc/level")
async def huc_level(huc: str) -> dict[str, int]:
    """Get the HUC level (2, 4, 6, 8, 10, 12). Equivalent to watershedtools::huc_level()."""
    try:
        level = hydro_service.huc_level(huc)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"level": level}


@router.get("/huc/parent")
async def parent_huc(huc: str, target_level: int) -> dict[str, str]:
    """Truncate to a coarser HUC level. Equivalent to watershedtools::parent_huc()."""
    try:
        parent = hydro_service.parent_huc(huc, target_level)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"parent_huc": parent}


# ── Watershed Boundary (DB-dependent) ───────────────────────────────


@router.get("/watershed", response_model=WatershedResponse)
async def get_watershed(
    comid: int | None = None,
    huc: str | None = None,
    db: AsyncSession = Depends(get_session),
) -> WatershedResponse:
    """Retrieve basin boundary via NLDI. Equivalent to watershedtools::get_watershed()."""
    if comid is None and huc is None:
        raise HTTPException(status_code=422, detail="Either comid or huc must be provided")

    try:
        boundary = await hydro_service.get_watershed(db, huc=huc, comid=comid)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if boundary is None:
        raise HTTPException(
            status_code=404,
            detail="Watershed boundary not found in cache",
        )

    shape = to_shape(boundary.geom)
    geojson_geom = json.loads(json.dumps(shape.__geo_interface__))

    return WatershedResponse(
        comid=comid,
        huc=boundary.huc_code,
        name=boundary.name,
        area_sq_km=float(boundary.area_sq_km) if boundary.area_sq_km else 0.0,
        boundary={
            "type": "Feature",
            "geometry": geojson_geom,
            "properties": {"huc_code": boundary.huc_code, "name": boundary.name},
        },
    )


# ── Network Tracing (DB-dependent) ──────────────────────────────────


@router.post("/trace/upstream", response_model=TraceResponse)
async def trace_upstream(
    request: TraceRequest,
    db: AsyncSession = Depends(get_session),
) -> TraceResponse:
    """Walk upstream through NHDPlus network. Equivalent to watershedtools::trace_upstream()."""
    flowlines = await hydro_service.trace_upstream(db, request.comid, request.max_distance_km)
    return _build_trace_response(request.comid, "upstream", flowlines)


@router.post("/trace/downstream", response_model=TraceResponse)
async def trace_downstream(
    request: TraceRequest,
    db: AsyncSession = Depends(get_session),
) -> TraceResponse:
    """Walk downstream through NHDPlus network. Equivalent to watershedtools::trace_downstream()."""
    flowlines = await hydro_service.trace_downstream(db, request.comid, request.max_distance_km)
    return _build_trace_response(request.comid, "downstream", flowlines)


# ── Pour Point Snapping (DB-dependent) ──────────────────────────────


@router.post("/snap", response_model=SnapResponse)
async def snap_pour_point(
    request: SnapRequest,
    db: AsyncSession = Depends(get_session),
) -> SnapResponse:
    """Snap a point to the nearest flowline. Equivalent to watershedtools::snap_pour_point()."""
    coords = request.point.geometry.coordinates  # type: ignore[union-attr]
    longitude, latitude = float(coords[0]), float(coords[1])

    result = await hydro_service.snap_pour_point(
        db, longitude, latitude, request.search_radius_m
    )
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"No flowline found within {request.search_radius_m}m",
        )

    return SnapResponse(
        snapped_point={
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [result["snapped_lon"], result["snapped_lat"]],
            },
            "properties": {},
        },
        comid=result["comid"],
        distance_m=result["distance_m"],
    )


# ── Feature Overlay (DB-dependent) ──────────────────────────────────


@router.post("/overlay", response_model=OverlayResponse)
async def overlay_features(
    request: OverlayRequest,
    db: AsyncSession = Depends(get_session),
) -> OverlayResponse:
    """Spatial join features to watershed polygons. Equivalent to watershedtools::overlay_features()."""
    features_dicts = [f.model_dump() for f in request.features.features]
    watershed_geom = request.watershed.geometry.model_dump()  # type: ignore[union-attr]

    results = await hydro_service.overlay_features(db, features_dicts, watershed_geom)

    overlay_results = [
        OverlayResult(
            feature=r["feature"],
            within_watershed=r["within_watershed"],
            intersection_pct=r["intersection_pct"],
        )
        for r in results
    ]
    within_count = sum(1 for r in overlay_results if r.within_watershed)

    return OverlayResponse(
        total_features=len(overlay_results),
        within_count=within_count,
        outside_count=len(overlay_results) - within_count,
        results=overlay_results,
    )


# ── Helpers ─────────────────────────────────────────────────────────


def _build_trace_response(
    origin_comid: int,
    direction: str,
    flowlines: list,
) -> TraceResponse:
    """Convert a list of Flowline ORM objects to a TraceResponse."""
    features = []
    total_km = 0.0
    for fl in flowlines:
        shape = to_shape(fl.geom)
        features.append({
            "type": "Feature",
            "geometry": json.loads(json.dumps(shape.__geo_interface__)),
            "properties": {
                "comid": fl.comid,
                "stream_name": fl.stream_name,
                "stream_order": fl.stream_order,
                "lengthkm": float(fl.lengthkm) if fl.lengthkm else 0.0,
            },
        })
        total_km += float(fl.lengthkm) if fl.lengthkm else 0.0

    return TraceResponse(
        origin_comid=origin_comid,
        direction=direction,
        flowline_count=len(features),
        total_length_km=round(total_km, 3),
        flowlines={
            "type": "FeatureCollection",
            "features": features,
        },
    )


