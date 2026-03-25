"""Hydro-engine service layer — domain logic for HUC operations, tracing, snapping, overlay.

Routers handle HTTP concerns; this module handles business logic.
Pure functions (validate_huc, huc_level, parent_huc) have no DB dependency.
Async functions (get_watershed, trace_*, snap_pour_point, overlay_features) require PostGIS.
"""

from collections.abc import Sequence

import structlog
from geoalchemy2.functions import ST_Area, ST_AsGeoJSON, ST_ClosestPoint, ST_Distance
from geoalchemy2.functions import ST_GeomFromGeoJSON, ST_Intersection, ST_SetSRID
from geoalchemy2.functions import ST_Transform, ST_Within
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from watershediq.db.models import Flowline, WatershedBoundary

log = structlog.get_logger()

VALID_HUC_LENGTHS: set[int] = {2, 4, 6, 8, 10, 12}


# ── Pure functions (no DB) ──────────────────────────────────────────


def validate_huc(huc: str) -> tuple[bool, int | None, str | None]:
    """Validate a HUC code and return (valid, level, error).

    Rules:
    - Must be a non-empty string
    - All characters must be numeric digits (leading zeros are significant)
    - Length must be one of 2, 4, 6, 8, 10, 12
    """
    if not huc:
        return False, None, "HUC code must not be empty"

    if not huc.isdigit():
        return False, None, f"HUC code must contain only digits, got '{huc}'"

    length = len(huc)
    if length not in VALID_HUC_LENGTHS:
        return (
            False,
            None,
            f"HUC code must be 2, 4, 6, 8, 10, or 12 digits, got {length}",
        )

    return True, length, None


def huc_level(huc: str) -> int:
    """Return the HUC level (2/4/6/8/10/12) for a validated HUC code.

    Raises ValueError if the HUC is invalid.
    """
    valid, level, error = validate_huc(huc)
    if not valid:
        raise ValueError(error)
    assert level is not None
    return level


def parent_huc(huc: str, target_level: int) -> str:
    """Truncate a HUC code to a coarser (smaller) level via prefix truncation.

    Raises ValueError if the HUC is invalid, target_level is not a valid HUC level,
    or target_level is not coarser than the input.
    """
    valid, current_level, error = validate_huc(huc)
    if not valid:
        raise ValueError(error)

    if target_level not in VALID_HUC_LENGTHS:
        raise ValueError(
            f"Target level must be one of {sorted(VALID_HUC_LENGTHS)}, got {target_level}"
        )

    assert current_level is not None
    if target_level >= current_level:
        raise ValueError(
            f"Target level ({target_level}) must be coarser than current level ({current_level})"
        )

    return huc[:target_level]


# ── Async functions (PostGIS) ───────────────────────────────────────


async def get_watershed(
    db: AsyncSession,
    *,
    huc: str | None = None,
    comid: int | None = None,
) -> WatershedBoundary | None:
    """Retrieve a cached watershed boundary by HUC code or COMID.

    Returns None if the boundary is not in the local cache.
    The router is responsible for triggering a data-broker fetch on cache miss.
    """
    if huc:
        valid, _, error = validate_huc(huc)
        if not valid:
            raise ValueError(error)
        stmt = select(WatershedBoundary).where(WatershedBoundary.huc_code == huc)
    elif comid is not None:
        # Look up the HUC8 for this COMID, then find the boundary
        flowline_stmt = select(Flowline.huc8).where(Flowline.comid == comid)
        result = await db.execute(flowline_stmt)
        huc8 = result.scalar_one_or_none()
        if huc8 is None:
            return None
        stmt = select(WatershedBoundary).where(WatershedBoundary.huc_code == huc8)
    else:
        raise ValueError("Either huc or comid must be provided")

    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def trace_upstream(
    db: AsyncSession,
    comid: int,
    max_distance_km: float | None = None,
) -> Sequence[Flowline]:
    """Walk upstream through NHDPlus network from a starting COMID.

    Uses a recursive CTE over the flowlines table's upstream_comids array.
    Optionally limits trace distance by cumulative lengthkm.
    """
    if max_distance_km is not None:
        cte_query = text("""
            WITH RECURSIVE upstream AS (
                SELECT comid, geom, huc8, upstream_comids, downstream_comid,
                       stream_order, lengthkm, cached_at, lengthkm AS cumulative_km
                FROM flowlines
                WHERE comid = :start_comid

                UNION ALL

                SELECT f.comid, f.geom, f.huc8, f.upstream_comids, f.downstream_comid,
                       f.stream_order, f.lengthkm, f.cached_at,
                       u.cumulative_km + f.lengthkm
                FROM flowlines f
                INNER JOIN upstream u ON f.comid = ANY(u.upstream_comids)
                WHERE u.cumulative_km + f.lengthkm <= :max_km
            )
            SELECT comid FROM upstream
        """)
        result = await db.execute(
            cte_query, {"start_comid": comid, "max_km": max_distance_km}
        )
    else:
        cte_query = text("""
            WITH RECURSIVE upstream AS (
                SELECT comid, upstream_comids
                FROM flowlines
                WHERE comid = :start_comid

                UNION ALL

                SELECT f.comid, f.upstream_comids
                FROM flowlines f
                INNER JOIN upstream u ON f.comid = ANY(u.upstream_comids)
            )
            SELECT comid FROM upstream
        """)
        result = await db.execute(cte_query, {"start_comid": comid})

    comids = [row[0] for row in result.fetchall()]
    if not comids:
        return []

    stmt = select(Flowline).where(Flowline.comid.in_(comids))
    flowline_result = await db.execute(stmt)
    return flowline_result.scalars().all()


async def trace_downstream(
    db: AsyncSession,
    comid: int,
    max_distance_km: float | None = None,
) -> Sequence[Flowline]:
    """Walk downstream through NHDPlus network from a starting COMID.

    Follows downstream_comid links iteratively.
    """
    if max_distance_km is not None:
        cte_query = text("""
            WITH RECURSIVE downstream AS (
                SELECT comid, downstream_comid, lengthkm, lengthkm AS cumulative_km
                FROM flowlines
                WHERE comid = :start_comid

                UNION ALL

                SELECT f.comid, f.downstream_comid, f.lengthkm,
                       d.cumulative_km + f.lengthkm
                FROM flowlines f
                INNER JOIN downstream d ON f.comid = d.downstream_comid
                WHERE d.cumulative_km + f.lengthkm <= :max_km
            )
            SELECT comid FROM downstream
        """)
        result = await db.execute(
            cte_query, {"start_comid": comid, "max_km": max_distance_km}
        )
    else:
        cte_query = text("""
            WITH RECURSIVE downstream AS (
                SELECT comid, downstream_comid
                FROM flowlines
                WHERE comid = :start_comid

                UNION ALL

                SELECT f.comid, f.downstream_comid
                FROM flowlines f
                INNER JOIN downstream d ON f.comid = d.downstream_comid
            )
            SELECT comid FROM downstream
        """)
        result = await db.execute(cte_query, {"start_comid": comid})

    comids = [row[0] for row in result.fetchall()]
    if not comids:
        return []

    stmt = select(Flowline).where(Flowline.comid.in_(comids))
    flowline_result = await db.execute(stmt)
    return flowline_result.scalars().all()


async def snap_pour_point(
    db: AsyncSession,
    longitude: float,
    latitude: float,
    search_radius_m: float = 500.0,
) -> dict | None:
    """Snap a point to the nearest NHDPlus flowline within search radius.

    Uses PostGIS ST_ClosestPoint and geography-based distance.
    Returns dict with snapped_lon, snapped_lat, comid, distance_m or None.
    """
    query = text("""
        SELECT
            f.comid,
            ST_X(ST_ClosestPoint(f.geom, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))) AS snap_lon,
            ST_Y(ST_ClosestPoint(f.geom, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326))) AS snap_lat,
            ST_Distance(
                f.geom::geography,
                ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
            ) AS distance_m
        FROM flowlines f
        WHERE ST_DWithin(
            f.geom::geography,
            ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
            :radius
        )
        ORDER BY distance_m
        LIMIT 1
    """)
    result = await db.execute(
        query,
        {"lon": longitude, "lat": latitude, "radius": search_radius_m},
    )
    row = result.fetchone()
    if row is None:
        return None

    return {
        "comid": row[0],
        "snapped_lon": float(row[1]),
        "snapped_lat": float(row[2]),
        "distance_m": float(row[3]),
    }


async def overlay_features(
    db: AsyncSession,
    features_geojson: list[dict],
    watershed_geojson: dict,
) -> list[dict]:
    """Spatial join features against a watershed boundary polygon.

    For each input feature, determines if it is within the watershed.
    For polygon features, computes intersection percentage.
    Uses PostGIS ST_Within and ST_Intersection/ST_Area.
    """
    results = []
    for feature in features_geojson:
        geom_json = feature.get("geometry", {})
        geom_type = geom_json.get("type", "")

        within_query = text("""
            SELECT ST_Within(
                ST_GeomFromGeoJSON(:feature_geom),
                ST_GeomFromGeoJSON(:watershed_geom)
            )
        """)
        within_result = await db.execute(
            within_query,
            {
                "feature_geom": _to_json_str(geom_json),
                "watershed_geom": _to_json_str(watershed_geojson),
            },
        )
        is_within = within_result.scalar() or False

        intersection_pct = None
        if geom_type in ("Polygon", "MultiPolygon"):
            pct_query = text("""
                SELECT
                    CASE
                        WHEN ST_Area(ST_GeomFromGeoJSON(:feature_geom)::geography) = 0 THEN 0
                        ELSE ST_Area(
                            ST_Intersection(
                                ST_GeomFromGeoJSON(:feature_geom),
                                ST_GeomFromGeoJSON(:watershed_geom)
                            )::geography
                        ) / ST_Area(ST_GeomFromGeoJSON(:feature_geom)::geography) * 100
                    END AS pct
            """)
            pct_result = await db.execute(
                pct_query,
                {
                    "feature_geom": _to_json_str(geom_json),
                    "watershed_geom": _to_json_str(watershed_geojson),
                },
            )
            intersection_pct = float(pct_result.scalar() or 0)

        results.append({
            "feature": feature,
            "within_watershed": is_within,
            "intersection_pct": intersection_pct,
        })

    return results


def _to_json_str(obj: dict) -> str:
    """Convert a dict to a JSON string for PostGIS functions."""
    import json
    return json.dumps(obj)
