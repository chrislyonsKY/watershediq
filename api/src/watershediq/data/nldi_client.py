"""NLDI REST API client — flowlines, basin boundaries, and gage discovery.

Base URL: https://labs.waterdata.usgs.gov/api/nldi/
All calls use httpx.AsyncClient with explicit timeouts per guardrails.
"""

from datetime import datetime, timezone

import httpx
import structlog

log = structlog.get_logger()

NLDI_BASE = "https://labs.waterdata.usgs.gov/api/nldi/linked-data"
TIMEOUT = httpx.Timeout(30.0, connect=10.0)
MAX_RETRIES = 3


async def _get_with_retry(url: str, params: dict | None = None) -> dict:
    """GET request with exponential backoff on 429/5xx."""
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        for attempt in range(MAX_RETRIES):
            resp = await client.get(url, params=params)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (429, 500, 502, 503, 504):
                wait = 2**attempt
                log.warning(
                    "nldi.retry",
                    url=url,
                    status=resp.status_code,
                    attempt=attempt + 1,
                    wait_seconds=wait,
                )
                import asyncio

                await asyncio.sleep(wait)
                continue
            resp.raise_for_status()
    raise httpx.HTTPStatusError(
        f"NLDI request failed after {MAX_RETRIES} retries",
        request=httpx.Request("GET", url),
        response=resp,
    )


async def fetch_flowlines_by_comid(
    comid: int,
    direction: str = "UT",
    distance_km: float = 9999,
) -> list[dict]:
    """Fetch flowlines by navigating from a COMID.

    Args:
        comid: Starting NHDPlus COMID.
        direction: "UT" (upstream) or "DM" (downstream mainstem)
                   or "DD" (downstream with diversions).
        distance_km: Max navigation distance in km.

    Returns:
        List of flowline feature dicts from the GeoJSON response.
    """
    url = f"{NLDI_BASE}/comid/{comid}/navigation/{direction}/flowlines"
    params = {"distance": str(distance_km)}
    log.info("nldi.fetch_flowlines", comid=comid, direction=direction, distance_km=distance_km)

    data = await _get_with_retry(url, params)
    features = data.get("features", [])
    log.info("nldi.fetch_flowlines.done", comid=comid, count=len(features))
    return features


async def fetch_basin(comid: int) -> dict | None:
    """Fetch the upstream basin boundary for a COMID.

    Returns:
        GeoJSON Feature dict with MultiPolygon or Polygon geometry, or None on failure.
    """
    url = f"{NLDI_BASE}/comid/{comid}/basin"
    log.info("nldi.fetch_basin", comid=comid)

    data = await _get_with_retry(url)
    features = data.get("features", [])
    if not features:
        log.warning("nldi.fetch_basin.empty", comid=comid)
        return None
    return features[0]


async def fetch_comid_info(comid: int) -> dict | None:
    """Fetch metadata for a single COMID (flowline feature).

    Returns:
        GeoJSON Feature dict or None if not found.
    """
    url = f"{NLDI_BASE}/comid/{comid}"
    log.info("nldi.fetch_comid", comid=comid)

    try:
        data = await _get_with_retry(url)
        features = data.get("features", [])
        return features[0] if features else None
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            return None
        raise


async def fetch_gages_by_comid(
    comid: int,
    direction: str = "UT",
    distance_km: float = 9999,
) -> list[dict]:
    """Discover USGS gages by navigating from a COMID.

    Returns:
        List of NWIS site feature dicts.
    """
    url = f"{NLDI_BASE}/comid/{comid}/navigation/{direction}/nwissite"
    params = {"distance": str(distance_km)}
    log.info("nldi.fetch_gages", comid=comid, direction=direction)

    data = await _get_with_retry(url, params)
    features = data.get("features", [])
    log.info("nldi.fetch_gages.done", comid=comid, count=len(features))
    return features


def parse_flowline_feature(feature: dict, huc8: str) -> dict:
    """Extract flowline data from an NLDI GeoJSON feature into DB-ready dict.

    Returns:
        Dict matching the Flowline ORM model columns.
    """
    props = feature.get("properties", {})
    comid_raw = props.get("comid") or props.get("nhdplus_comid") or props.get("identifier")

    return {
        "comid": int(comid_raw) if comid_raw else 0,
        "geom": feature.get("geometry"),
        "huc8": huc8,
        "upstream_comids": [],
        "downstream_comid": None,
        "stream_order": props.get("streamorde") or props.get("stream_order"),
        "stream_name": props.get("gnis_name") or props.get("name"),
        "lengthkm": props.get("lengthkm"),
        "cached_at": datetime.now(timezone.utc),
    }
