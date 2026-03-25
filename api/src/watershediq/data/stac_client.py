"""STAC catalog client — DEM tile discovery via Planetary Computer.

Base URL: https://planetarycomputer.microsoft.com/api/stac/v1
Implements the DEM resolution hierarchy from architecture.md:
  1. KyFromAbove 5ft (~1.524m) — Kentucky only
  2. 3DEP 1m — where available
  3. 3DEP 1/3 arc-second (~10m) — full CONUS fallback

All calls use httpx.AsyncClient with explicit timeouts per guardrails.
"""

import httpx
import structlog

log = structlog.get_logger()

STAC_BASE = "https://planetarycomputer.microsoft.com/api/stac/v1"
TIMEOUT = httpx.Timeout(30.0, connect=10.0)
MAX_RETRIES = 3

# DEM resolution hierarchy — ordered from best to worst
RESOLUTION_HIERARCHY: list[dict] = [
    {
        "collections": ["3dep-seamless"],
        "label": "1m 3DEP",
        "max_gsd": 1.5,  # Items with gsd <= 1.5m count as 1m class
        "resolution_m": 1.0,
    },
    {
        "collections": ["3dep-seamless"],
        "label": "10m 3DEP",
        "max_gsd": 15.0,  # 1/3 arc-second ~ 10m
        "resolution_m": 10.0,
    },
]


async def _post_with_retry(url: str, json_body: dict) -> dict:
    """POST request with exponential backoff on 429/5xx."""
    import asyncio

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        resp = None
        for attempt in range(MAX_RETRIES):
            resp = await client.post(url, json=json_body)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (429, 500, 502, 503, 504):
                wait = 2**attempt
                log.warning(
                    "stac.retry",
                    url=url,
                    status=resp.status_code,
                    attempt=attempt + 1,
                    wait_seconds=wait,
                )
                await asyncio.sleep(wait)
                continue
            resp.raise_for_status()
        raise httpx.HTTPStatusError(
            f"STAC request failed after {MAX_RETRIES} retries",
            request=httpx.Request("POST", url),
            response=resp,  # type: ignore[arg-type]
        )


async def search_dem_tiles(
    bbox: str,
    collections: list[str] | None = None,
) -> list[dict]:
    """Search Planetary Computer STAC for DEM tiles covering the bbox.

    Args:
        bbox: Bounding box string "west,south,east,north" (EPSG:4326).
        collections: STAC collection IDs to search. Defaults to ["3dep-seamless"].

    Returns:
        List of STAC item dicts with id, collection, bbox, properties, and assets.
    """
    bbox_floats = [float(x) for x in bbox.split(",")]
    if len(bbox_floats) != 4:
        raise ValueError(f"bbox must have 4 components, got {len(bbox_floats)}")

    target_collections = collections or ["3dep-seamless"]

    search_body = {
        "bbox": bbox_floats,
        "collections": target_collections,
        "limit": 100,
    }

    url = f"{STAC_BASE}/search"
    log.info("stac.search", bbox=bbox, collections=target_collections)

    data = await _post_with_retry(url, search_body)
    features = data.get("features", [])

    tiles = []
    for item in features:
        props = item.get("properties", {})
        assets = item.get("assets", {})

        # Prefer the "data" asset, fall back to first available
        asset_key = "data" if "data" in assets else next(iter(assets), None)
        asset_href = assets.get(asset_key, {}).get("href", "") if asset_key else ""

        tile = {
            "tile_id": item.get("id", ""),
            "collection": item.get("collection", ""),
            "bbox": item.get("bbox", []),
            "gsd": props.get("gsd"),
            "asset_href": asset_href,
            "properties": props,
        }
        tiles.append(tile)

    log.info("stac.search.done", tile_count=len(tiles), collections=target_collections)
    return tiles


def select_best_resolution(
    tiles: list[dict],
) -> tuple[list[dict], str, float]:
    """Select the best resolution tiles from the hierarchy.

    Implements the resolution hierarchy:
      1. 3DEP 1m (gsd <= 1.5m)
      2. 3DEP 1/3 arc-second ~10m (gsd <= 15m)

    If high-resolution tiles cover the AOI, only those are returned.
    Falls back to coarser resolution if no fine tiles exist.

    Args:
        tiles: List of STAC item dicts from search_dem_tiles.

    Returns:
        Tuple of (selected_tiles, human_label, resolution_m).
    """
    if not tiles:
        return [], "none", 0.0

    for level in RESOLUTION_HIERARCHY:
        matching = [
            t for t in tiles
            if t.get("gsd") is not None and float(t["gsd"]) <= level["max_gsd"]
        ]
        if matching:
            # For the 1m tier, filter out coarser items that also passed
            if level["resolution_m"] == 1.0:
                matching = [
                    t for t in matching
                    if float(t["gsd"]) <= level["max_gsd"]
                ]
            log.info(
                "stac.select_resolution",
                label=level["label"],
                resolution_m=level["resolution_m"],
                tile_count=len(matching),
            )
            return matching, level["label"], level["resolution_m"]

    # Fallback: return all tiles with the coarsest label
    fallback = RESOLUTION_HIERARCHY[-1]
    log.warning("stac.select_resolution.fallback", tile_count=len(tiles))
    return tiles, fallback["label"], fallback["resolution_m"]
