"""Data-broker service layer — cache-or-fetch orchestration for all external data sources.

Implements the cache-or-fetch pattern from ai-dev/patterns.md:
1. Check PostGIS cache (persistent, long-lived)
2. On miss, fetch from external API
3. Persist to PostGIS + update CacheMetadata
"""

import json
from datetime import datetime, timedelta, timezone

import structlog
from geoalchemy2.shape import from_shape, to_shape
from shapely.geometry import LineString, MultiPolygon, Polygon, shape
from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from watershediq.data import nldi_client, stac_client, storet_client, usgs_client
from watershediq.db.config import settings
from watershediq.db.models import (
    CacheMetadata,
    DemTileIndex,
    Flowline,
    GageCache,
    WatershedBoundary,
)

log = structlog.get_logger()


# ── Cache Helpers ───────────────────────────────────────────────────


async def _is_cache_fresh(
    db: AsyncSession,
    cache_key: str,
) -> bool:
    """Check if a cache entry exists and hasn't expired."""
    stmt = select(CacheMetadata).where(CacheMetadata.cache_key == cache_key)
    result = await db.execute(stmt)
    meta = result.scalar_one_or_none()
    if meta is None:
        return False
    return meta.expires_at > datetime.now(timezone.utc)


async def _update_cache_metadata(
    db: AsyncSession,
    cache_key: str,
    cache_type: str,
    ttl_seconds: int,
    record_count: int | None = None,
) -> None:
    """Insert or update cache metadata tracking."""
    now = datetime.now(timezone.utc)
    stmt = insert(CacheMetadata).values(
        cache_key=cache_key,
        cache_type=cache_type,
        fetched_at=now,
        expires_at=now + timedelta(seconds=ttl_seconds),
        record_count=record_count,
    ).on_conflict_do_update(
        index_elements=["cache_key"],
        set_={
            "fetched_at": now,
            "expires_at": now + timedelta(seconds=ttl_seconds),
            "record_count": record_count,
        },
    )
    await db.execute(stmt)


# ── NLDI Flowlines ──────────────────────────────────────────────────


async def get_flowlines_for_huc8(
    db: AsyncSession,
    huc8: str,
) -> list[Flowline]:
    """Get flowlines for a HUC8, fetching from NLDI on cache miss.

    Cache granularity is HUC8 — when any flowline in a HUC8 is requested,
    all cached flowlines for that HUC8 are returned.
    """
    cache_key = f"flowlines:huc8:{huc8}"

    if await _is_cache_fresh(db, cache_key):
        log.info("data.flowlines.cache_hit", huc8=huc8)
        stmt = select(Flowline).where(Flowline.huc8 == huc8)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    log.info("data.flowlines.cache_miss", huc8=huc8)
    # We need a COMID in this HUC8 to start navigation.
    # Check if we have any existing flowlines for this HUC8.
    existing_stmt = select(Flowline.comid).where(Flowline.huc8 == huc8).limit(1)
    existing = await db.execute(existing_stmt)
    seed_comid = existing.scalar_one_or_none()

    if seed_comid is None:
        # No seed COMID — caller must provide one or use a different entry point.
        log.warning("data.flowlines.no_seed", huc8=huc8)
        return []

    return await fetch_and_cache_flowlines(db, seed_comid, huc8)


async def get_flowlines_by_comid(
    db: AsyncSession,
    comid: int,
) -> list[Flowline]:
    """Get flowlines by navigating from a COMID, caching the results.

    Discovers the HUC8 from the COMID feature and caches all navigation results
    under that HUC8.
    """
    # Check if this COMID is already cached
    stmt = select(Flowline).where(Flowline.comid == comid)
    result = await db.execute(stmt)
    existing = result.scalar_one_or_none()

    if existing:
        huc8 = existing.huc8
        cache_key = f"flowlines:huc8:{huc8}"
        if await _is_cache_fresh(db, cache_key):
            log.info("data.flowlines.cache_hit", comid=comid, huc8=huc8)
            all_stmt = select(Flowline).where(Flowline.huc8 == huc8)
            all_result = await db.execute(all_stmt)
            return list(all_result.scalars().all())

    # Fetch COMID info to get HUC8
    comid_info = await nldi_client.fetch_comid_info(comid)
    if comid_info is None:
        log.warning("data.flowlines.comid_not_found", comid=comid)
        return []

    props = comid_info.get("properties", {})
    huc8 = props.get("reachcode", "")[:8] if props.get("reachcode") else "00000000"

    return await fetch_and_cache_flowlines(db, comid, huc8)


async def fetch_and_cache_flowlines(
    db: AsyncSession,
    comid: int,
    huc8: str,
) -> list[Flowline]:
    """Fetch flowlines from NLDI by upstream navigation and persist to PostGIS."""
    features = await nldi_client.fetch_flowlines_by_comid(
        comid, direction="UT", distance_km=9999
    )

    if not features:
        return []

    now = datetime.now(timezone.utc)
    flowline_rows = []

    for feat in features:
        parsed = nldi_client.parse_flowline_feature(feat, huc8)
        if not parsed["comid"] or not parsed["geom"]:
            continue

        geom = shape(parsed["geom"])
        if not isinstance(geom, LineString):
            continue

        flowline_rows.append({
            "comid": parsed["comid"],
            "geom": from_shape(geom, srid=4326),
            "huc8": huc8,
            "upstream_comids": parsed["upstream_comids"],
            "downstream_comid": parsed["downstream_comid"],
            "stream_order": parsed["stream_order"],
            "stream_name": parsed["stream_name"],
            "lengthkm": parsed["lengthkm"],
            "cached_at": now,
        })

    if flowline_rows:
        # Upsert — on conflict update cached_at and geometry
        stmt = insert(Flowline).values(flowline_rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=["comid"],
            set_={
                "geom": stmt.excluded.geom,
                "huc8": stmt.excluded.huc8,
                "stream_order": stmt.excluded.stream_order,
                "stream_name": stmt.excluded.stream_name,
                "lengthkm": stmt.excluded.lengthkm,
                "cached_at": stmt.excluded.cached_at,
            },
        )
        await db.execute(stmt)
        await _update_cache_metadata(
            db, f"flowlines:huc8:{huc8}", "nldi_flowlines",
            settings.nldi_cache_ttl, len(flowline_rows),
        )
        await db.commit()

    log.info("data.flowlines.cached", huc8=huc8, count=len(flowline_rows))

    # Return all flowlines for this HUC8
    all_stmt = select(Flowline).where(Flowline.huc8 == huc8)
    all_result = await db.execute(all_stmt)
    return list(all_result.scalars().all())


# ── NLDI Basin Boundaries ──────────────────────────────────────────


async def get_basin(
    db: AsyncSession,
    comid: int,
) -> WatershedBoundary | None:
    """Get a basin boundary for a COMID, fetching from NLDI on cache miss."""
    # Check for cached boundary by looking up huc8 for comid
    fl_stmt = select(Flowline.huc8).where(Flowline.comid == comid)
    fl_result = await db.execute(fl_stmt)
    huc8 = fl_result.scalar_one_or_none()

    if huc8:
        cache_key = f"basin:huc8:{huc8}"
        wb_stmt = select(WatershedBoundary).where(WatershedBoundary.huc_code == huc8)
        wb_result = await db.execute(wb_stmt)
        cached = wb_result.scalar_one_or_none()
        if cached and await _is_cache_fresh(db, cache_key):
            log.info("data.basin.cache_hit", comid=comid, huc8=huc8)
            return cached

    # Fetch from NLDI
    feature = await nldi_client.fetch_basin(comid)
    if feature is None:
        return None

    geom_dict = feature.get("geometry", {})
    geom = shape(geom_dict)

    # Ensure MultiPolygon
    if isinstance(geom, Polygon):
        geom = MultiPolygon([geom])
    elif not isinstance(geom, MultiPolygon):
        log.warning("data.basin.unexpected_geom_type", type=type(geom).__name__)
        return None

    huc_code = huc8 or f"comid_{comid}"
    now = datetime.now(timezone.utc)

    # Compute area in sq km using geography cast
    area_query = text(
        "SELECT ST_Area(ST_GeomFromText(:wkt, 4326)::geography) / 1e6"
    )
    area_result = await db.execute(area_query, {"wkt": geom.wkt})
    area_sq_km = float(area_result.scalar() or 0)

    stmt = insert(WatershedBoundary).values(
        huc_code=huc_code,
        huc_level=len(huc_code) if huc_code.isdigit() else 0,
        geom=from_shape(geom, srid=4326),
        name=feature.get("properties", {}).get("name"),
        area_sq_km=round(area_sq_km, 4),
        cached_at=now,
    ).on_conflict_do_update(
        index_elements=["huc_code"],
        set_={
            "geom": from_shape(geom, srid=4326),
            "area_sq_km": round(area_sq_km, 4),
            "cached_at": now,
        },
    )
    await db.execute(stmt)
    await _update_cache_metadata(
        db, f"basin:huc8:{huc_code}", "nldi_basin",
        settings.nldi_cache_ttl, 1,
    )
    await db.commit()

    wb_stmt = select(WatershedBoundary).where(WatershedBoundary.huc_code == huc_code)
    wb_result = await db.execute(wb_stmt)
    return wb_result.scalar_one_or_none()


# ── USGS Instantaneous Values ──────────────────────────────────────


async def get_streamflow(
    db: AsyncSession,
    *,
    site_nos: list[str] | None = None,
    bbox: str | None = None,
) -> tuple[list[dict], bool]:
    """Get current streamflow data, updating gage_cache on fetch.

    Returns:
        Tuple of (observations list, was_cached bool).
    """
    if not site_nos and not bbox:
        raise ValueError("Either site_nos or bbox must be provided")

    # Check if we have fresh cached data for these specific sites
    if site_nos:
        cache_key = f"usgs_iv:sites:{','.join(sorted(site_nos))}"
    else:
        cache_key = f"usgs_iv:bbox:{bbox}"

    if await _is_cache_fresh(db, cache_key):
        log.info("data.streamflow.cache_hit", cache_key=cache_key)
        if site_nos:
            stmt = select(GageCache).where(GageCache.site_no.in_(site_nos))
        else:
            # For bbox, return all cached gages (caller handles extent filtering)
            stmt = select(GageCache)
        result = await db.execute(stmt)
        gages = result.scalars().all()
        return [_gage_to_observation(g) for g in gages], True

    # Fetch from USGS Water Services
    observations = await usgs_client.fetch_instantaneous_values(
        site_nos=site_nos, bbox=bbox,
    )

    # Update gage_cache
    now = datetime.now(timezone.utc)
    for obs in observations:
        lat = obs.get("latitude")
        lon = obs.get("longitude")
        if lat is None or lon is None:
            continue

        from shapely.geometry import Point

        point = Point(float(lon), float(lat))
        stmt = insert(GageCache).values(
            site_no=obs["site_no"],
            site_name=obs.get("site_name"),
            geom=from_shape(point, srid=4326),
            latest_discharge_cfs=obs.get("discharge_cfs"),
            latest_gage_height_ft=obs.get("gage_height_ft"),
            latest_water_temp_c=obs.get("water_temp_c"),
            observation_time=obs.get("observation_time"),
            fetched_at=now,
        ).on_conflict_do_update(
            index_elements=["site_no"],
            set_={
                "site_name": obs.get("site_name"),
                "latest_discharge_cfs": obs.get("discharge_cfs"),
                "latest_gage_height_ft": obs.get("gage_height_ft"),
                "latest_water_temp_c": obs.get("water_temp_c"),
                "observation_time": obs.get("observation_time"),
                "fetched_at": now,
            },
        )
        await db.execute(stmt)

    await _update_cache_metadata(
        db, cache_key, "usgs_iv",
        settings.usgs_cache_ttl, len(observations),
    )
    await db.commit()

    log.info("data.streamflow.fetched", count=len(observations))
    return observations, False


def _gage_to_observation(gage: GageCache) -> dict:
    """Convert a GageCache ORM object to an observation dict."""
    return {
        "site_no": gage.site_no,
        "site_name": gage.site_name or "",
        "discharge_cfs": float(gage.latest_discharge_cfs) if gage.latest_discharge_cfs else None,
        "gage_height_ft": float(gage.latest_gage_height_ft) if gage.latest_gage_height_ft else None,
        "water_temp_c": float(gage.latest_water_temp_c) if gage.latest_water_temp_c else None,
        "observation_time": gage.observation_time.isoformat() if gage.observation_time else None,
    }


# ── Gage Discovery ─────────────────────────────────────────────────


async def get_gages_in_bbox(
    db: AsyncSession,
    bbox: str,
) -> list[GageCache]:
    """Return cached gages within a bounding box.

    Falls back to NLDI discovery if no cached gages exist.
    """
    west, south, east, north = (float(x) for x in bbox.split(","))

    stmt = select(GageCache).where(
        text(
            "ST_Within(geom, ST_MakeEnvelope(:west, :south, :east, :north, 4326))"
        )
    ).params(west=west, south=south, east=east, north=north)

    result = await db.execute(stmt)
    gages = list(result.scalars().all())

    if gages:
        log.info("data.gages.cache_hit", bbox=bbox, count=len(gages))
        return gages

    # No cached gages — try fetching fresh streamflow for this bbox
    # which will populate the gage_cache as a side effect
    observations, _ = await get_streamflow(db, bbox=bbox)
    if observations:
        result = await db.execute(stmt)
        gages = list(result.scalars().all())

    log.info("data.gages.fetched", bbox=bbox, count=len(gages))
    return gages


# ── STAC DEM Tiles ─────────────────────────────────────────────────


async def get_dem_tiles(
    db: AsyncSession,
    bbox: str,
) -> tuple[list[dict], str, float]:
    """Get DEM tiles for an AOI, using cache-or-fetch pattern.

    Checks PostGIS dem_tile_index for cached tiles within the bbox.
    On miss, searches STAC catalogs and persists results.

    Returns:
        Tuple of (tile_info_dicts, resolution_label, resolution_m).
    """
    cache_key = f"stac:dem:{bbox}"

    if await _is_cache_fresh(db, cache_key):
        log.info("data.dem_tiles.cache_hit", bbox=bbox)
        west, south, east, north = (float(x) for x in bbox.split(","))
        stmt = select(DemTileIndex).where(
            text(
                "ST_Intersects(bbox, ST_MakeEnvelope(:west, :south, :east, :north, 4326))"
            )
        ).params(west=west, south=south, east=east, north=north)
        result = await db.execute(stmt)
        cached_tiles = list(result.scalars().all())

        if cached_tiles:
            tile_dicts = [
                {
                    "tile_id": t.tile_id,
                    "collection": t.stac_collection,
                    "resolution_m": float(t.resolution_m),
                    "asset_href": t.asset_href,
                    "bbox": _tile_bbox_to_list(t),
                }
                for t in cached_tiles
            ]
            # Determine label from resolution
            res_m = float(cached_tiles[0].resolution_m)
            label = _resolution_label(res_m)
            return tile_dicts, label, res_m

    log.info("data.dem_tiles.cache_miss", bbox=bbox)

    # Fetch from STAC
    raw_tiles = await stac_client.search_dem_tiles(bbox)
    selected, label, resolution_m = stac_client.select_best_resolution(raw_tiles)

    if not selected:
        return [], "none", 0.0

    # Persist to dem_tile_index
    now = datetime.now(timezone.utc)
    for tile in selected:
        tile_bbox = tile.get("bbox", [])
        if len(tile_bbox) == 4:
            from shapely.geometry import box

            poly = box(tile_bbox[0], tile_bbox[1], tile_bbox[2], tile_bbox[3])
            geom = from_shape(poly, srid=4326)
        else:
            continue

        stmt = insert(DemTileIndex).values(
            tile_id=tile["tile_id"],
            stac_collection=tile.get("collection", "3dep-seamless"),
            resolution_m=resolution_m,
            bbox=geom,
            asset_href=tile.get("asset_href", ""),
            cached_at=now,
        ).on_conflict_do_update(
            index_elements=["tile_id"],
            set_={
                "resolution_m": resolution_m,
                "bbox": geom,
                "asset_href": tile.get("asset_href", ""),
                "cached_at": now,
            },
        )
        await db.execute(stmt)

    await _update_cache_metadata(
        db, cache_key, "stac_dem",
        settings.stac_cache_ttl, len(selected),
    )
    await db.commit()

    tile_dicts = [
        {
            "tile_id": t["tile_id"],
            "collection": t.get("collection", "3dep-seamless"),
            "resolution_m": resolution_m,
            "asset_href": t.get("asset_href", ""),
            "bbox": t.get("bbox", []),
        }
        for t in selected
    ]

    log.info("data.dem_tiles.cached", bbox=bbox, count=len(tile_dicts), label=label)
    return tile_dicts, label, resolution_m


def _tile_bbox_to_list(tile: DemTileIndex) -> list[float]:
    """Extract bbox coordinates from a DemTileIndex ORM polygon."""
    poly = to_shape(tile.bbox)
    return list(poly.bounds)


def _resolution_label(resolution_m: float) -> str:
    """Map a resolution in meters to a human-readable label."""
    if resolution_m <= 1.6:
        return "1m 3DEP"
    return "10m 3DEP"


# ── EPA STORET Water Quality ───────────────────────────────────────


async def get_water_quality(
    db: AsyncSession,
    *,
    bbox: str | None = None,
    huc: str | None = None,
    site_id: str | None = None,
) -> tuple[list[dict], bool]:
    """Get water quality observations, using cache-or-fetch pattern.

    Returns:
        Tuple of (observations list, was_cached bool).
    """
    if not bbox and not huc and not site_id:
        raise ValueError("At least one of bbox, huc, or site_id must be provided")

    parts = []
    if bbox:
        parts.append(f"bbox:{bbox}")
    if huc:
        parts.append(f"huc:{huc}")
    if site_id:
        parts.append(f"site:{site_id}")
    cache_key = f"storet:{','.join(parts)}"

    if await _is_cache_fresh(db, cache_key):
        log.info("data.water_quality.cache_hit", cache_key=cache_key)
        # For STORET, we don't persist individual rows to PostGIS
        # (no ORM table for WQ observations). Re-fetch is cheap at 1hr TTL.
        # Return empty cached marker — caller will get fresh data next time.
        # Actually re-fetch since we have no WQ ORM table yet.

    log.info("data.water_quality.cache_miss", cache_key=cache_key)
    observations = await storet_client.fetch_water_quality(
        bbox=bbox, huc=huc, site_id=site_id,
    )

    await _update_cache_metadata(
        db, cache_key, "storet_wq",
        settings.storet_cache_ttl, len(observations),
    )
    await db.commit()

    log.info("data.water_quality.fetched", count=len(observations))
    return observations, False
