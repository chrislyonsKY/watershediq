"""Tool execution layer — maps LLM tool calls to core API HTTP requests.

Each tool maps 1:1 to a core API endpoint. The AI engine has NO direct
database access; all data flows through the core API over HTTP.
"""

from __future__ import annotations

from typing import Any

import httpx
import structlog

logger = structlog.get_logger()

# ── Tool → Endpoint Mapping ──────────────────────────────────────────

TOOL_ENDPOINT_MAP: dict[str, dict[str, Any]] = {
    "validate_huc": {
        "method": "POST",
        "path": "/hydro/huc/validate",
        "body_params": ["huc_codes"],
    },
    "trace_upstream": {
        "method": "POST",
        "path": "/hydro/trace/upstream",
        "body_params": ["comid", "max_distance_km"],
    },
    "trace_downstream": {
        "method": "POST",
        "path": "/hydro/trace/downstream",
        "body_params": ["comid"],
    },
    "get_watershed": {
        "method": "GET",
        "path": "/hydro/watershed",
        "query_params": ["comid", "huc"],
    },
    "get_streamflow": {
        "method": "GET",
        "path": "/data/usgs/iv",
        "query_params": ["site_nos", "bbox"],
    },
    "get_water_quality": {
        "method": "GET",
        "path": "/data/storet/results",
        "query_params": ["bbox", "huc", "site_id"],
    },
    "delineate_watershed": {
        "method": "POST",
        "path": "/compute/delineate",
        "body_params": ["longitude", "latitude"],
    },
}


async def execute_tool(
    client: httpx.AsyncClient,
    tool_name: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    """Execute a single tool call by dispatching to the core API.

    Args:
        client: Shared httpx client with base_url pointed at the core API.
        tool_name: Name matching a key in TOOL_ENDPOINT_MAP.
        arguments: Arguments from the LLM tool call.

    Returns:
        JSON response dict from the core API, or an error dict on failure.
    """
    mapping = TOOL_ENDPOINT_MAP.get(tool_name)
    if mapping is None:
        logger.warning("tool.unknown", tool_name=tool_name)
        return {"error": f"Unknown tool: {tool_name}"}

    method: str = mapping["method"]
    path: str = mapping["path"]

    logger.info(
        "tool.execute",
        tool_name=tool_name,
        method=method,
        path=path,
        arguments=arguments,
    )

    try:
        if method == "GET":
            query_keys: list[str] = mapping.get("query_params", [])
            params = {k: v for k, v in arguments.items() if k in query_keys and v is not None}
            response = await client.get(path, params=params)
        else:
            body_keys: list[str] = mapping.get("body_params", [])
            body = {k: v for k, v in arguments.items() if k in body_keys and v is not None}
            response = await client.post(path, json=body)

        response.raise_for_status()
        result: dict[str, Any] = response.json()

        logger.info(
            "tool.success",
            tool_name=tool_name,
            status_code=response.status_code,
        )
        return result

    except httpx.TimeoutException:
        logger.error("tool.timeout", tool_name=tool_name, path=path)
        return {"error": f"Timeout calling core API: {path}"}
    except httpx.HTTPStatusError as exc:
        logger.error(
            "tool.http_error",
            tool_name=tool_name,
            status_code=exc.response.status_code,
            detail=exc.response.text[:500],
        )
        return {
            "error": f"Core API returned {exc.response.status_code}",
            "detail": exc.response.text[:500],
        }
    except httpx.HTTPError as exc:
        logger.error("tool.network_error", tool_name=tool_name, error=str(exc))
        return {"error": f"Network error calling core API: {exc}"}


def data_source_for_tool(tool_name: str) -> str:
    """Return a human-readable data source label for a tool."""
    sources: dict[str, str] = {
        "validate_huc": "USGS Watershed Boundary Dataset",
        "trace_upstream": "NHDPlus Flowline Network",
        "trace_downstream": "NHDPlus Flowline Network",
        "get_watershed": "USGS NLDI Basin Service",
        "get_streamflow": "USGS Water Services (Instantaneous Values)",
        "get_water_quality": "EPA STORET / Water Quality Portal",
        "delineate_watershed": "3DEP / DEM Delineation Service",
    }
    return sources.get(tool_name, tool_name)
