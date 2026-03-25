"""EPA Water Quality Portal (STORET/WQX) client — water quality observations.

Base URL: https://www.waterqualitydata.us/
Fetches monitoring results in WQX format and parses into WaterQualityObservation fields.
All calls use httpx.AsyncClient with explicit timeouts per guardrails.
"""

import asyncio
from datetime import datetime, timezone

import httpx
import structlog

log = structlog.get_logger()

WQP_BASE = "https://www.waterqualitydata.us"
TIMEOUT = httpx.Timeout(60.0, connect=10.0)
MAX_RETRIES = 3


async def _get_with_retry(url: str, params: dict) -> list[dict]:
    """GET request with retry, expecting JSON array response."""
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        resp = None
        for attempt in range(MAX_RETRIES):
            resp = await client.get(url, params=params)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (429, 500, 502, 503, 504):
                wait = 2**attempt
                log.warning(
                    "storet.retry",
                    url=url,
                    status=resp.status_code,
                    attempt=attempt + 1,
                    wait_seconds=wait,
                )
                await asyncio.sleep(wait)
                continue
            resp.raise_for_status()
        raise httpx.HTTPStatusError(
            f"WQP request failed after {MAX_RETRIES} retries",
            request=httpx.Request("GET", url),
            response=resp,  # type: ignore[arg-type]
        )


async def fetch_water_quality(
    *,
    bbox: str | None = None,
    huc: str | None = None,
    site_id: str | None = None,
) -> list[dict]:
    """Fetch water quality observations from the Water Quality Portal.

    At least one of bbox, huc, or site_id must be provided.

    Args:
        bbox: Bounding box string "west,south,east,north" (EPSG:4326).
        huc: HUC code (any level — 2, 4, 8, 10, 12).
        site_id: Monitoring location identifier (e.g., "USGS-03287500").

    Returns:
        List of observation dicts matching WaterQualityObservation model fields.
    """
    if not bbox and not huc and not site_id:
        raise ValueError("At least one of bbox, huc, or site_id must be provided")

    params: dict[str, str] = {
        "mimeType": "application/json",
        "sorted": "no",
        "dataProfile": "narrowResult",
    }

    if bbox:
        params["bBox"] = bbox
    if huc:
        params["huc"] = huc
    if site_id:
        params["siteid"] = site_id

    url = f"{WQP_BASE}/data/Result/search"
    log.info("storet.fetch", bbox=bbox, huc=huc, site_id=site_id)

    raw_results = await _get_with_retry(url, params)
    observations = _parse_wqx_results(raw_results)
    log.info("storet.fetch.done", observation_count=len(observations))
    return observations


def _parse_wqx_results(results: list[dict]) -> list[dict]:
    """Parse WQX narrow result JSON into WaterQualityObservation-compatible dicts.

    The WQP narrow result profile returns objects with keys like:
      - MonitoringLocationIdentifier
      - MonitoringLocationName
      - CharacteristicName
      - ResultMeasureValue
      - ResultMeasure/MeasureUnitCode
      - ActivityStartDate
      - ActivityStartTime/Time
      - LatitudeMeasure
      - LongitudeMeasure
    """
    observations = []

    for row in results:
        location_id = row.get("MonitoringLocationIdentifier", "")
        location_name = row.get("MonitoringLocationName", "")
        characteristic = row.get("CharacteristicName", "")

        # Parse result value
        raw_value = row.get("ResultMeasureValue")
        try:
            result_value = float(raw_value) if raw_value is not None and raw_value != "" else None
        except (ValueError, TypeError):
            result_value = None

        result_unit = row.get("ResultMeasure/MeasureUnitCode")

        # Parse date/time
        date_str = row.get("ActivityStartDate", "")
        time_str = row.get("ActivityStartTime/Time", "")
        sample_date = _parse_datetime(date_str, time_str)

        if not sample_date:
            continue  # Skip records without valid dates

        # Build location GeoJSON if coordinates exist
        lat = row.get("LatitudeMeasure")
        lon = row.get("LongitudeMeasure")
        location = None
        if lat is not None and lon is not None:
            try:
                location = {
                    "type": "Feature",
                    "geometry": {
                        "type": "Point",
                        "coordinates": [float(lon), float(lat)],
                    },
                    "properties": {},
                }
            except (ValueError, TypeError):
                location = None

        observations.append({
            "monitoring_location_id": location_id,
            "monitoring_location_name": location_name,
            "characteristic_name": characteristic,
            "result_value": result_value,
            "result_unit": result_unit,
            "sample_date": sample_date,
            "location": location,
        })

    return observations


def _parse_datetime(date_str: str, time_str: str) -> datetime | None:
    """Parse WQX date and time strings into a datetime.

    WQX uses formats like "2026-03-15" for date and "14:30:00" for time.
    """
    if not date_str:
        return None

    try:
        if time_str:
            combined = f"{date_str}T{time_str}"
            return datetime.fromisoformat(combined).replace(tzinfo=timezone.utc)
        return datetime.fromisoformat(date_str).replace(tzinfo=timezone.utc)
    except ValueError:
        return None
