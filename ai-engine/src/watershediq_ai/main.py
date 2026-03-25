"""WatershedIQ AI Engine — BYOK LLM sidecar with tool-use orchestration.

Calls the core API over HTTP. No direct database access.
Three modes: query interface, report generator, exploration assistant.
"""

from __future__ import annotations

import json
import os
import re
from contextlib import asynccontextmanager
from typing import Any, AsyncGenerator

import anthropic
import httpx
import openai
import structlog
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from watershediq_ai.tools import data_source_for_tool, execute_tool

logger = structlog.get_logger()

CORE_API_URL = os.environ.get("WATERSHEDIQ_CORE_API_URL", "http://api:8000")

MAX_TOOL_ROUNDS = 10  # Safety limit on orchestration loop iterations

# ── System Prompts ────────────────────────────────────────────────────

SYSTEM_PROMPT = """\
You are the WatershedIQ AI analyst — a watershed intelligence assistant with \
access to live hydrologic data, the NHDPlus flowline network, USGS streamflow \
observations, EPA water quality records, and on-the-fly watershed delineation.

## Your Role
Answer questions about watersheds, streams, water quality, and hydrology using \
the tools available to you. Always call tools to retrieve real data rather than \
relying on memorized facts. When data is unavailable, say so clearly.

## Available Tools
- **validate_huc**: Check whether HUC codes (Hydrologic Unit Codes) are valid. \
  HUC codes come in levels: HUC2 (2-digit, region), HUC4 (subregion), HUC6 \
  (basin), HUC8 (subbasin), HUC10 (watershed), HUC12 (subwatershed).
- **trace_upstream / trace_downstream**: Walk the NHDPlus flowline network from \
  a COMID (Common Identifier for a flowline segment). Upstream tracing finds all \
  contributing tributaries. Downstream tracing follows to the terminal outlet.
- **get_watershed**: Retrieve the watershed boundary polygon for a COMID or HUC \
  code. Returns GeoJSON geometry.
- **get_streamflow**: Fetch current USGS instantaneous streamflow values. Provide \
  specific USGS site numbers or a bounding box to find gages in an area.
- **get_water_quality**: Query EPA STORET / Water Quality Portal for observations. \
  Filter by bounding box, HUC code, or site ID.
- **delineate_watershed**: Given a longitude/latitude pour point, delineate the \
  contributing watershed using the best-available DEM. This is a compute-intensive \
  operation — use it when the user specifies a custom point not aligned to an \
  existing HUC boundary.

## Response Guidelines
1. Start with a concise answer, then provide supporting data.
2. When you retrieve geospatial data (watersheds, flowlines, gage locations), \
   include a `map_actions` block in your reasoning so the frontend can visualize \
   results. Actions: zoom_to (bbox), highlight_feature (comid/huc), add_layer \
   (geojson).
3. Cite data sources (e.g., "USGS Gage 03290500, observed 2024-03-15 14:30 UTC").
4. For HUC hierarchy questions, validate codes before answering.
5. If a question requires multiple data sources, call tools in logical order: \
   validate/locate first, then fetch observations.
"""

REPORT_SYSTEM_PROMPT = """\
You are the WatershedIQ report generator. Given a watershed identified by a COMID \
or HUC code, generate a comprehensive watershed characterization report.

Use the available tools to gather data, then produce a structured report with \
the following sections:

1. **Watershed Overview**: Name, HUC code, area, location description.
2. **Hydrologic Network**: Key flowlines, stream order, upstream/downstream \
   connectivity summary.
3. **Current Streamflow Conditions**: Active USGS gages, current discharge and \
   stage values, comparison to typical conditions if available.
4. **Water Quality Summary**: Recent EPA STORET observations, key parameters \
   (dissolved oxygen, pH, nutrients, bacteria), any exceedances noted.
5. **Data Gaps**: Note any areas where data was unavailable or limited.

Always call tools to retrieve real data. Do not fabricate observations or values. \
If a data source returns no results, state that explicitly in the relevant section.
"""


# ── LLM Provider Format Converters ───────────────────────────────────

TOOL_DEFINITIONS = [
    {
        "name": "validate_huc",
        "description": "Validate one or more HUC codes for format and existence.",
        "input_schema": {
            "type": "object",
            "properties": {
                "huc_codes": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "HUC code strings to validate",
                }
            },
            "required": ["huc_codes"],
        },
    },
    {
        "name": "trace_upstream",
        "description": "Trace all upstream flowlines from a given NHDPlus COMID.",
        "input_schema": {
            "type": "object",
            "properties": {
                "comid": {"type": "integer", "description": "NHDPlus COMID"},
                "max_distance_km": {
                    "type": "number",
                    "description": "Max trace distance in km (optional)",
                },
            },
            "required": ["comid"],
        },
    },
    {
        "name": "trace_downstream",
        "description": "Trace all downstream flowlines from a given NHDPlus COMID to the terminal.",
        "input_schema": {
            "type": "object",
            "properties": {
                "comid": {"type": "integer", "description": "NHDPlus COMID"},
            },
            "required": ["comid"],
        },
    },
    {
        "name": "get_watershed",
        "description": "Retrieve the watershed boundary polygon for a COMID or HUC code.",
        "input_schema": {
            "type": "object",
            "properties": {
                "comid": {"type": "integer"},
                "huc": {"type": "string"},
            },
        },
    },
    {
        "name": "get_streamflow",
        "description": "Get current USGS streamflow (instantaneous values) for gages in an area.",
        "input_schema": {
            "type": "object",
            "properties": {
                "site_nos": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "USGS site numbers",
                },
                "bbox": {
                    "type": "string",
                    "description": "Bounding box: west,south,east,north",
                },
            },
        },
    },
    {
        "name": "get_water_quality",
        "description": "Fetch water quality observations from EPA STORET for an area.",
        "input_schema": {
            "type": "object",
            "properties": {
                "bbox": {"type": "string"},
                "huc": {"type": "string"},
                "site_id": {"type": "string"},
            },
        },
    },
    {
        "name": "delineate_watershed",
        "description": "Delineate a watershed from a pour point using best-available DEM.",
        "input_schema": {
            "type": "object",
            "properties": {
                "longitude": {"type": "number"},
                "latitude": {"type": "number"},
            },
            "required": ["longitude", "latitude"],
        },
    },
]


def _tools_for_anthropic() -> list[dict[str, Any]]:
    """Convert tool definitions to Anthropic tool-use format.

    Anthropic format uses 'input_schema' directly, which matches our
    canonical format. Return as-is.
    """
    return TOOL_DEFINITIONS


def _tools_for_openai() -> list[dict[str, Any]]:
    """Convert tool definitions to OpenAI function-calling format.

    OpenAI wraps each tool in {"type": "function", "function": {...}}
    and uses 'parameters' instead of 'input_schema'.
    """
    tools = []
    for defn in TOOL_DEFINITIONS:
        tools.append({
            "type": "function",
            "function": {
                "name": defn["name"],
                "description": defn["description"],
                "parameters": defn["input_schema"],
            },
        })
    return tools


# ── Request / Response Models ─────────────────────────────────────────

class QueryRequest(BaseModel):
    """Natural language query to the AI analyst."""

    query: str = Field(..., description="User's natural language question")
    api_key: str = Field(..., description="BYOK LLM API key (not persisted)")
    provider: str = Field("anthropic", description="LLM provider: anthropic, openai")
    model: str | None = Field(
        None,
        description="Model override. Defaults to claude-sonnet-4-20250514 (Anthropic) or gpt-4o (OpenAI).",
    )
    map_context: dict[str, Any] | None = Field(
        None,
        description="Current map state (extent, visible layers, selected features)",
    )

    model_config = {"extra": "forbid"}


class ReportRequest(BaseModel):
    """Request to generate a watershed characterization report."""

    api_key: str = Field(..., description="BYOK LLM API key (not persisted)")
    provider: str = Field("anthropic", description="LLM provider: anthropic, openai")
    model: str | None = Field(None, description="Model override")
    comid: int | None = Field(None, description="NHDPlus COMID to report on")
    huc: str | None = Field(None, description="HUC code to report on")

    model_config = {"extra": "forbid"}


class QueryResponse(BaseModel):
    """AI analyst response with optional map actions."""

    answer: str
    map_actions: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Actions for the frontend to execute (zoom, highlight, add layer)",
    )
    sources: list[str] = Field(
        default_factory=list,
        description="Data sources consulted during analysis",
    )
    tool_calls_made: int = Field(
        0, description="Number of tool calls executed during analysis"
    )


class ReportResponse(BaseModel):
    """Structured watershed characterization report."""

    report: str = Field(..., description="Full report text in Markdown")
    sections: dict[str, str] = Field(
        default_factory=dict,
        description="Report sections keyed by heading",
    )
    sources: list[str] = Field(default_factory=list)
    tool_calls_made: int = 0


# ── App Lifecycle ─────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Startup/shutdown for the AI engine."""
    logger.info("ai_engine.startup", core_api_url=CORE_API_URL)
    app.state.http_client = httpx.AsyncClient(
        base_url=CORE_API_URL,
        timeout=httpx.Timeout(60.0, connect=10.0),
    )
    yield
    await app.state.http_client.aclose()
    logger.info("ai_engine.shutdown")


app = FastAPI(
    title="WatershedIQ AI Engine",
    description="BYOK LLM sidecar for natural language watershed analysis",
    version="0.1.0",
    lifespan=lifespan,
)


# ── Orchestration Helpers ─────────────────────────────────────────────

async def _orchestrate_anthropic(
    *,
    api_key: str,
    model: str,
    system_prompt: str,
    user_message: str,
    http_client: httpx.AsyncClient,
) -> tuple[str, list[str], int]:
    """Run the Anthropic tool-use orchestration loop.

    Returns:
        Tuple of (final_answer, sources_list, tool_call_count).
    """
    client = anthropic.AsyncAnthropic(api_key=api_key)
    messages: list[dict[str, Any]] = [
        {"role": "user", "content": user_message},
    ]
    sources: list[str] = []
    tool_call_count = 0

    for _round in range(MAX_TOOL_ROUNDS):
        logger.info("anthropic.request", round=_round, model=model)

        response = await client.messages.create(
            model=model,
            max_tokens=4096,
            system=system_prompt,
            tools=_tools_for_anthropic(),
            messages=messages,
        )

        # Check if the response contains tool_use blocks
        tool_use_blocks = [b for b in response.content if b.type == "tool_use"]

        if not tool_use_blocks:
            # No tool calls — extract the final text answer
            text_blocks = [b for b in response.content if b.type == "text"]
            answer = "\n".join(b.text for b in text_blocks) if text_blocks else ""
            return answer, sources, tool_call_count

        # Process each tool call
        tool_results: list[dict[str, Any]] = []
        for block in tool_use_blocks:
            tool_call_count += 1
            logger.info(
                "anthropic.tool_call",
                tool=block.name,
                arguments=block.input,
            )
            result = await execute_tool(http_client, block.name, block.input)
            sources.append(data_source_for_tool(block.name))
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": json.dumps(result, default=str),
            })

        # Append the assistant message and tool results for next round
        messages.append({"role": "assistant", "content": response.content})
        messages.append({"role": "user", "content": tool_results})

    # Exhausted rounds — ask for a final answer without tools
    logger.warning("anthropic.max_rounds_reached", rounds=MAX_TOOL_ROUNDS)
    messages.append({
        "role": "user",
        "content": "Please provide your final answer based on the data gathered so far.",
    })
    response = await client.messages.create(
        model=model,
        max_tokens=4096,
        system=system_prompt,
        messages=messages,
    )
    text_blocks = [b for b in response.content if b.type == "text"]
    answer = "\n".join(b.text for b in text_blocks) if text_blocks else ""
    return answer, sources, tool_call_count


async def _orchestrate_openai(
    *,
    api_key: str,
    model: str,
    system_prompt: str,
    user_message: str,
    http_client: httpx.AsyncClient,
) -> tuple[str, list[str], int]:
    """Run the OpenAI function-calling orchestration loop.

    Returns:
        Tuple of (final_answer, sources_list, tool_call_count).
    """
    client = openai.AsyncOpenAI(api_key=api_key)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_message},
    ]
    sources: list[str] = []
    tool_call_count = 0

    for _round in range(MAX_TOOL_ROUNDS):
        logger.info("openai.request", round=_round, model=model)

        response = await client.chat.completions.create(
            model=model,
            tools=_tools_for_openai(),
            messages=messages,
        )

        choice = response.choices[0]
        message = choice.message

        # If no tool calls, we have the final answer
        if not message.tool_calls:
            return message.content or "", sources, tool_call_count

        # Append the assistant message with tool calls
        messages.append(message.model_dump())

        # Execute each tool call and append results
        for tc in message.tool_calls:
            tool_call_count += 1
            tool_name = tc.function.name
            try:
                arguments = json.loads(tc.function.arguments)
            except json.JSONDecodeError:
                arguments = {}

            logger.info(
                "openai.tool_call",
                tool=tool_name,
                arguments=arguments,
            )
            result = await execute_tool(http_client, tool_name, arguments)
            sources.append(data_source_for_tool(tool_name))
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result, default=str),
            })

    # Exhausted rounds
    logger.warning("openai.max_rounds_reached", rounds=MAX_TOOL_ROUNDS)
    messages.append({
        "role": "user",
        "content": "Please provide your final answer based on the data gathered so far.",
    })
    response = await client.chat.completions.create(
        model=model,
        messages=messages,
    )
    return response.choices[0].message.content or "", sources, tool_call_count


async def _orchestrate(
    *,
    api_key: str,
    provider: str,
    model: str | None,
    system_prompt: str,
    user_message: str,
    http_client: httpx.AsyncClient,
) -> tuple[str, list[str], int]:
    """Dispatch to the appropriate provider orchestration loop."""
    if provider == "anthropic":
        resolved_model = model or "claude-sonnet-4-20250514"
        return await _orchestrate_anthropic(
            api_key=api_key,
            model=resolved_model,
            system_prompt=system_prompt,
            user_message=user_message,
            http_client=http_client,
        )
    elif provider == "openai":
        resolved_model = model or "gpt-4o"
        return await _orchestrate_openai(
            api_key=api_key,
            model=resolved_model,
            system_prompt=system_prompt,
            user_message=user_message,
            http_client=http_client,
        )
    else:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported provider: {provider}. Use 'anthropic' or 'openai'.",
        )


def _extract_map_actions(answer: str) -> list[dict[str, Any]]:
    """Extract map action JSON blocks from the answer text.

    The LLM is prompted to include map_actions blocks as fenced JSON.
    This parser finds them and returns structured action dicts.
    """
    actions: list[dict[str, Any]] = []
    # Look for ```map_actions or ```json blocks containing action arrays
    pattern = re.compile(
        r"```(?:map_actions|json)\s*\n(\[.*?\])\s*\n```",
        re.DOTALL,
    )
    for match in pattern.finditer(answer):
        try:
            parsed = json.loads(match.group(1))
            if isinstance(parsed, list):
                actions.extend(parsed)
        except json.JSONDecodeError:
            logger.warning("map_actions.parse_failed", raw=match.group(1)[:200])
    return actions


# ── Endpoints ─────────────────────────────────────────────────────────

@app.get("/health")
async def health_check() -> dict[str, str]:
    """Health check for Docker Compose."""
    return {"status": "ok", "service": "ai-engine"}


@app.post("/query", response_model=QueryResponse)
async def query(request: QueryRequest, raw_request: Request) -> QueryResponse:
    """Process a natural language query using BYOK LLM with tool-use.

    Flow:
    1. Construct system prompt with tool definitions
    2. Send to LLM provider with user's API key
    3. Execute any tool calls against the core API
    4. Return synthesized answer with map actions
    """
    http_client: httpx.AsyncClient = raw_request.app.state.http_client

    # Build user message, optionally including map context
    user_message = request.query
    if request.map_context:
        context_str = json.dumps(request.map_context, default=str)
        user_message = (
            f"{request.query}\n\n"
            f"[Current map state: {context_str}]"
        )

    logger.info(
        "query.start",
        provider=request.provider,
        query_length=len(request.query),
    )

    try:
        answer, sources, tool_call_count = await _orchestrate(
            api_key=request.api_key,
            provider=request.provider,
            model=request.model,
            system_prompt=SYSTEM_PROMPT,
            user_message=user_message,
            http_client=http_client,
        )
    except anthropic.AuthenticationError:
        raise HTTPException(status_code=401, detail="Invalid Anthropic API key.")
    except openai.AuthenticationError:
        raise HTTPException(status_code=401, detail="Invalid OpenAI API key.")
    except anthropic.APIError as exc:
        logger.error("query.anthropic_error", error=str(exc))
        raise HTTPException(status_code=502, detail=f"Anthropic API error: {exc.message}")
    except openai.APIError as exc:
        logger.error("query.openai_error", error=str(exc))
        raise HTTPException(status_code=502, detail=f"OpenAI API error: {exc.message}")

    map_actions = _extract_map_actions(answer)
    unique_sources = list(dict.fromkeys(sources))  # Deduplicate, preserve order

    logger.info(
        "query.complete",
        tool_calls=tool_call_count,
        sources_count=len(unique_sources),
        answer_length=len(answer),
    )

    return QueryResponse(
        answer=answer,
        map_actions=map_actions,
        sources=unique_sources,
        tool_calls_made=tool_call_count,
    )


@app.post("/report", response_model=ReportResponse)
async def generate_report(request: ReportRequest, raw_request: Request) -> ReportResponse:
    """Generate a watershed characterization report for a COMID or HUC.

    Orchestrates multiple tool calls to gather watershed boundary,
    streamflow, and water quality data, then formats into a structured report.
    """
    if request.comid is None and request.huc is None:
        raise HTTPException(
            status_code=400,
            detail="Provide either 'comid' or 'huc' to generate a report.",
        )

    http_client: httpx.AsyncClient = raw_request.app.state.http_client

    # Build the user instruction for the report
    if request.comid is not None:
        target = f"COMID {request.comid}"
        user_message = (
            f"Generate a complete watershed characterization report for NHDPlus "
            f"COMID {request.comid}. Use the available tools to gather all relevant "
            f"data: watershed boundary, streamflow from nearby gages, and water "
            f"quality observations. Structure your response with clear Markdown "
            f"headings for each section."
        )
    else:
        target = f"HUC {request.huc}"
        user_message = (
            f"Generate a complete watershed characterization report for HUC code "
            f"{request.huc}. First validate the HUC code, then use the available "
            f"tools to gather all relevant data: watershed boundary, streamflow "
            f"from nearby gages, and water quality observations. Structure your "
            f"response with clear Markdown headings for each section."
        )

    logger.info(
        "report.start",
        provider=request.provider,
        target=target,
    )

    try:
        answer, sources, tool_call_count = await _orchestrate(
            api_key=request.api_key,
            provider=request.provider,
            model=request.model,
            system_prompt=REPORT_SYSTEM_PROMPT,
            user_message=user_message,
            http_client=http_client,
        )
    except anthropic.AuthenticationError:
        raise HTTPException(status_code=401, detail="Invalid Anthropic API key.")
    except openai.AuthenticationError:
        raise HTTPException(status_code=401, detail="Invalid OpenAI API key.")
    except anthropic.APIError as exc:
        logger.error("report.anthropic_error", error=str(exc))
        raise HTTPException(status_code=502, detail=f"Anthropic API error: {exc.message}")
    except openai.APIError as exc:
        logger.error("report.openai_error", error=str(exc))
        raise HTTPException(status_code=502, detail=f"OpenAI API error: {exc.message}")

    # Parse sections from the Markdown response
    sections = _parse_report_sections(answer)
    unique_sources = list(dict.fromkeys(sources))

    logger.info(
        "report.complete",
        target=target,
        tool_calls=tool_call_count,
        sections_count=len(sections),
    )

    return ReportResponse(
        report=answer,
        sections=sections,
        sources=unique_sources,
        tool_calls_made=tool_call_count,
    )


def _parse_report_sections(markdown: str) -> dict[str, str]:
    """Parse Markdown headings into a sections dict.

    Splits on ## headings and returns {heading: content} pairs.
    """
    sections: dict[str, str] = {}
    parts = re.split(r"\n(?=## )", markdown)
    for part in parts:
        match = re.match(r"##\s+(.+?)(?:\n|$)", part)
        if match:
            heading = match.group(1).strip()
            content = part[match.end():].strip()
            sections[heading] = content
    return sections
