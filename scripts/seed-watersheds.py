#!/usr/bin/env python3
"""Pre-seed PostGIS with the top 20 major US watersheds.

Run on first deployment to eliminate cold-start latency for the most commonly
accessed regions. Fetches basin boundaries from the WBD ArcGIS REST service
for each HUC2/HUC8 region and inserts into the PostGIS cache tables.

Usage:
    python scripts/seed-watersheds.py

Requires:
    - PostGIS running and schema initialized (init-db.sql)
    - DATABASE_URL environment variable set
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import asyncpg
import httpx
import structlog

logger = structlog.get_logger()

# Top 20 major US watersheds by HUC2 + key HUC8 subbasins
# These represent the most commonly accessed regions nationally.
SEED_WATERSHEDS = [
    # HUC2 regions (major river basins)
    {"huc": "01", "name": "New England"},
    {"huc": "02", "name": "Mid-Atlantic"},
    {"huc": "03", "name": "South Atlantic-Gulf"},
    {"huc": "04", "name": "Great Lakes"},
    {"huc": "05", "name": "Ohio"},
    {"huc": "06", "name": "Tennessee"},
    {"huc": "07", "name": "Upper Mississippi"},
    {"huc": "08", "name": "Lower Mississippi"},
    {"huc": "09", "name": "Souris-Red-Rainy"},
    {"huc": "10", "name": "Missouri"},
    {"huc": "11", "name": "Arkansas-White-Red"},
    {"huc": "12", "name": "Texas-Gulf"},
    {"huc": "13", "name": "Rio Grande"},
    {"huc": "14", "name": "Upper Colorado"},
    {"huc": "15", "name": "Lower Colorado"},
    {"huc": "16", "name": "Great Basin"},
    {"huc": "17", "name": "Pacific Northwest"},
    {"huc": "18", "name": "California"},
    # Key HUC8 subbasins for Kentucky coverage
    {"huc": "05100205", "name": "Elkhorn Creek"},
    {"huc": "05100101", "name": "North Fork Kentucky River"},
]

# WBD ArcGIS REST service layer mapping by HUC level
# https://hydro.nationalmap.gov/arcgis/rest/services/wbd/MapServer
WBD_BASE = "https://hydro.nationalmap.gov/arcgis/rest/services/wbd/MapServer"
WBD_LAYER_BY_LEVEL = {
    2: 1,   # HUC2 → layer 1
    4: 2,   # HUC4 → layer 2
    6: 3,   # HUC6 → layer 3
    8: 4,   # HUC8 → layer 4
    10: 5,  # HUC10 → layer 5
    12: 6,  # HUC12 → layer 6
}

# User-Agent per data-handling guardrails
USER_AGENT = "WatershedIQ/0.1.0 (https://github.com/chrislyonsKY/watershediq)"

# Timeouts for external API calls
HTTP_TIMEOUT = httpx.Timeout(60.0, connect=10.0)

# Cache TTL for WBD boundaries: 30 days (from config.py)
WBD_CACHE_TTL_SECONDS = 2_592_000

# Maximum retries for HTTP requests
MAX_RETRIES = 3


def _huc_level(huc: str) -> int:
    """Return the HUC level based on code length."""
    return len(huc)


def _dsn_from_url(database_url: str) -> str:
    """Convert a SQLAlchemy-style URL to an asyncpg DSN.

    Strips the ``+asyncpg`` dialect suffix so asyncpg can parse the URL
    directly.
    """
    return database_url.replace("postgresql+asyncpg://", "postgresql://")


async def _get_with_retry(
    client: httpx.AsyncClient,
    url: str,
    params: dict | None = None,
) -> dict:
    """GET request with exponential backoff on 429/5xx."""
    last_resp: httpx.Response | None = None
    for attempt in range(MAX_RETRIES):
        resp = await client.get(url, params=params)
        last_resp = resp
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code in (429, 500, 502, 503, 504):
            wait = 2**attempt
            logger.warning(
                "http.retry",
                url=url,
                status=resp.status_code,
                attempt=attempt + 1,
                wait_seconds=wait,
            )
            await asyncio.sleep(wait)
            continue
        resp.raise_for_status()

    msg = f"Request failed after {MAX_RETRIES} retries: {url}"
    raise httpx.HTTPStatusError(
        msg,
        request=httpx.Request("GET", url),
        response=last_resp,  # type: ignore[arg-type]
    )


async def _is_cached_fresh(pool: asyncpg.Pool, cache_key: str) -> bool:
    """Check if a cache_metadata entry exists and has not expired."""
    row = await pool.fetchrow(
        "SELECT expires_at FROM cache_metadata WHERE cache_key = $1",
        cache_key,
    )
    if row is None:
        return False
    expires_at: datetime = row["expires_at"]
    # Ensure comparison is timezone-aware
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at > datetime.now(timezone.utc)


async def _upsert_cache_metadata(
    pool: asyncpg.Pool,
    cache_key: str,
    cache_type: str,
    record_count: int,
) -> None:
    """Insert or update a cache_metadata row."""
    now = datetime.now(timezone.utc)
    expires = now + timedelta(seconds=WBD_CACHE_TTL_SECONDS)
    await pool.execute(
        """
        INSERT INTO cache_metadata (cache_key, cache_type, fetched_at, expires_at, record_count)
        VALUES ($1, $2, $3, $4, $5)
        ON CONFLICT (cache_key) DO UPDATE
            SET fetched_at = EXCLUDED.fetched_at,
                expires_at = EXCLUDED.expires_at,
                record_count = EXCLUDED.record_count
        """,
        cache_key,
        cache_type,
        now,
        expires,
        record_count,
    )


async def _fetch_wbd_boundary(
    client: httpx.AsyncClient,
    huc: str,
) -> dict | None:
    """Fetch a WBD boundary polygon from the ArcGIS REST service.

    Returns the first GeoJSON feature, or None if not found.
    """
    huc_level = _huc_level(huc)
    layer_id = WBD_LAYER_BY_LEVEL.get(huc_level)
    if layer_id is None:
        logger.error("wbd.unsupported_huc_level", huc=huc, huc_level=huc_level)
        return None

    huc_field = f"huc{huc_level}"
    url = f"{WBD_BASE}/{layer_id}/query"
    params = {
        "where": f"{huc_field}='{huc}'",
        "outFields": f"{huc_field},name,areasqkm",
        "f": "geojson",
        "outSR": "4326",
    }

    logger.info("wbd.fetch", huc=huc, layer_id=layer_id, url=url)
    data = await _get_with_retry(client, url, params)

    features = data.get("features", [])
    if not features:
        logger.warning("wbd.empty_response", huc=huc)
        return None

    return features[0]


def _extract_geojson_geometry(feature: dict) -> str | None:
    """Extract geometry from a GeoJSON feature and return as JSON string.

    Promotes Polygon to MultiPolygon for consistency with the
    watershed_boundaries table schema.
    """
    geom = feature.get("geometry")
    if geom is None:
        return None

    # The table expects MULTIPOLYGON; promote if needed
    if geom.get("type") == "Polygon":
        geom = {
            "type": "MultiPolygon",
            "coordinates": [geom["coordinates"]],
        }

    return json.dumps(geom)


async def seed_watershed(
    client: httpx.AsyncClient,
    pool: asyncpg.Pool,
    huc: str,
    name: str,
) -> None:
    """Fetch and cache a single watershed's boundary."""
    cache_key = f"wbd:{huc}"
    log = logger.bind(huc=huc, name=name)

    # Skip if already cached and fresh
    if await _is_cached_fresh(pool, cache_key):
        log.info("seed.skip_cached")
        return

    log.info("seed.start")

    # Fetch WBD boundary
    feature = await _fetch_wbd_boundary(client, huc)
    if feature is None:
        log.warning("seed.no_boundary")
        return

    geom_json = _extract_geojson_geometry(feature)
    if geom_json is None:
        log.warning("seed.no_geometry")
        return

    props = feature.get("properties", {})
    huc_level = _huc_level(huc)

    # Parse area; field name varies by service response
    area_sq_km: float | None = None
    raw_area = props.get("areasqkm") or props.get("AREASQKM")
    if raw_area is not None:
        try:
            area_sq_km = float(raw_area)
        except (ValueError, TypeError):
            pass

    # Resolve display name: prefer API response, fall back to seed list name
    boundary_name = props.get("name") or props.get("NAME") or name

    # Upsert into watershed_boundaries
    await pool.execute(
        """
        INSERT INTO watershed_boundaries (huc_code, huc_level, geom, name, area_sq_km, cached_at)
        VALUES ($1, $2, ST_GeomFromGeoJSON($3), $4, $5, $6)
        ON CONFLICT (huc_code) DO UPDATE
            SET geom = ST_GeomFromGeoJSON(EXCLUDED.geom::text),
                name = EXCLUDED.name,
                area_sq_km = EXCLUDED.area_sq_km,
                cached_at = EXCLUDED.cached_at
        """,
        huc,
        huc_level,
        geom_json,
        boundary_name,
        area_sq_km,
        datetime.now(timezone.utc),
    )

    # Update cache_metadata
    await _upsert_cache_metadata(pool, cache_key, "wbd_boundary", record_count=1)

    log.info("seed.complete")


async def main() -> None:
    """Run the seeding pipeline."""
    database_url = os.environ.get(
        "DATABASE_URL",
        "postgresql+asyncpg://watershediq:watershediq@localhost:5433/watershediq",
    )
    dsn = _dsn_from_url(database_url)

    logger.info(
        "seed.pipeline.start",
        watershed_count=len(SEED_WATERSHEDS),
    )

    # Connect to PostGIS
    try:
        pool = await asyncpg.create_pool(dsn, min_size=1, max_size=3)
    except Exception:
        logger.exception("seed.db_connect_failed")
        sys.exit(1)

    succeeded = 0
    failed = 0

    try:
        async with httpx.AsyncClient(
            timeout=HTTP_TIMEOUT,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            for ws in SEED_WATERSHEDS:
                try:
                    await seed_watershed(client, pool, ws["huc"], ws["name"])
                    succeeded += 1
                except Exception:
                    logger.exception(
                        "seed.failed",
                        huc=ws["huc"],
                        name=ws["name"],
                    )
                    failed += 1
    finally:
        await pool.close()

    logger.info(
        "seed.pipeline.complete",
        succeeded=succeeded,
        failed=failed,
        total=len(SEED_WATERSHEDS),
    )

    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
