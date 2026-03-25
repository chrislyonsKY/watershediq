"""USGS Water Services IV API client — instantaneous streamflow values.

Base URL: https://waterservices.usgs.gov/nwis/iv/
Parameter codes: 00060 (discharge), 00065 (gage height), 00010 (water temp).
All calls use httpx.AsyncClient with explicit timeouts per guardrails.
"""

from datetime import datetime, timezone

import httpx
import structlog

log = structlog.get_logger()

USGS_IV_BASE = "https://waterservices.usgs.gov/nwis/iv/"
TIMEOUT = httpx.Timeout(30.0, connect=10.0)
PARAM_CODES = "00060,00065,00010"  # discharge, gage height, water temp


async def fetch_instantaneous_values(
    *,
    site_nos: list[str] | None = None,
    bbox: str | None = None,
) -> list[dict]:
    """Fetch current instantaneous values from USGS Water Services.

    Args:
        site_nos: List of USGS site numbers (e.g., ["03287500"]).
        bbox: Bounding box string "west,south,east,north" (EPSG:4326).

    Returns:
        List of parsed observation dicts ready for response models.
    """
    params: dict[str, str] = {
        "format": "json",
        "parameterCd": PARAM_CODES,
        "siteStatus": "active",
    }

    if site_nos:
        params["sites"] = ",".join(site_nos)
    elif bbox:
        params["bBox"] = bbox
    else:
        raise ValueError("Either site_nos or bbox must be provided")

    log.info("usgs.fetch_iv", sites=site_nos, bbox=bbox)

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        resp = await client.get(USGS_IV_BASE, params=params)
        resp.raise_for_status()
        data = resp.json()

    return _parse_iv_response(data)


def _parse_iv_response(data: dict) -> list[dict]:
    """Parse USGS IV JSON response into observation dicts.

    The USGS IV response nests time series under value.timeSeries[].
    Each time series has a variable and values array.
    """
    observations: dict[str, dict] = {}
    time_series = data.get("value", {}).get("timeSeries", [])

    for ts in time_series:
        source_info = ts.get("sourceInfo", {})
        site_no = source_info.get("siteCode", [{}])[0].get("value", "")
        site_name = source_info.get("siteName", "")
        geo = source_info.get("geoLocation", {}).get("geogLocation", {})

        variable = ts.get("variable", {})
        var_code = variable.get("variableCode", [{}])[0].get("value", "")

        values_list = ts.get("values", [{}])[0].get("value", [])
        if not values_list:
            continue

        latest = values_list[-1]
        raw_value = latest.get("value")
        timestamp = latest.get("dateTime", "")

        if site_no not in observations:
            observations[site_no] = {
                "site_no": site_no,
                "site_name": site_name,
                "latitude": geo.get("latitude"),
                "longitude": geo.get("longitude"),
                "discharge_cfs": None,
                "gage_height_ft": None,
                "water_temp_c": None,
                "observation_time": timestamp,
            }

        obs = observations[site_no]
        try:
            value = float(raw_value) if raw_value and raw_value != "-999999" else None
        except (ValueError, TypeError):
            value = None

        if var_code == "00060":
            obs["discharge_cfs"] = value
        elif var_code == "00065":
            obs["gage_height_ft"] = value
        elif var_code == "00010":
            obs["water_temp_c"] = value

        if timestamp:
            obs["observation_time"] = timestamp

    result = list(observations.values())
    log.info("usgs.fetch_iv.done", gage_count=len(result))
    return result
