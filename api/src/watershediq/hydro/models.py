"""Hydro-engine Pydantic models — request/response schemas for all hydro operations."""

from geojson_pydantic import Feature, FeatureCollection, LineString, MultiPolygon, Point
from pydantic import BaseModel, Field


# ── HUC Operations ─────────────────────────────────────────────────

class HucValidationRequest(BaseModel):
    """Request to validate one or more HUC codes."""

    huc_codes: list[str] = Field(
        ...,
        description="List of HUC code strings to validate (e.g., ['05', '0510', '05100205'])",
        min_length=1,
    )


class HucValidationResult(BaseModel):
    """Validation result for a single HUC code."""

    huc: str
    valid: bool
    level: int | None = Field(None, description="HUC level if valid (2/4/6/8/10/12)")
    error: str | None = Field(None, description="Reason for invalidity")


class HucValidationResponse(BaseModel):
    """Response containing validation results for all submitted HUC codes."""

    results: list[HucValidationResult]


# ── Network Tracing ────────────────────────────────────────────────

class TraceRequest(BaseModel):
    """Request to trace upstream or downstream from a COMID."""

    comid: int = Field(..., description="NHDPlus COMID to trace from")
    max_distance_km: float | None = Field(
        None,
        description="Maximum trace distance in km. None = trace to headwaters/terminal.",
        gt=0,
    )


class TraceResponse(BaseModel):
    """Response containing traced flowlines as a GeoJSON FeatureCollection."""

    origin_comid: int
    direction: str = Field(..., pattern="^(upstream|downstream)$")
    flowline_count: int
    total_length_km: float
    flowlines: FeatureCollection


# ── Pour Point Snapping ────────────────────────────────────────────

class SnapRequest(BaseModel):
    """Request to snap a point to the nearest NHDPlus flowline."""

    point: Feature[Point, dict] = Field(
        ..., description="GeoJSON Point feature to snap (EPSG:4326)"
    )
    search_radius_m: float = Field(
        500.0,
        description="Maximum search radius in meters",
        gt=0,
        le=10000,
    )


class SnapResponse(BaseModel):
    """Response containing the snapped point and matched COMID."""

    snapped_point: Feature[Point, dict]
    comid: int
    distance_m: float = Field(..., description="Distance from original to snapped point")
    stream_name: str | None = None


# ── Watershed Boundary ─────────────────────────────────────────────

class WatershedResponse(BaseModel):
    """Response containing a watershed boundary polygon."""

    comid: int | None = None
    huc: str | None = None
    name: str | None = None
    area_sq_km: float
    boundary: Feature[MultiPolygon, dict]


# ── Feature Overlay ────────────────────────────────────────────────

class OverlayRequest(BaseModel):
    """Request to spatially join features against watershed boundaries."""

    features: FeatureCollection = Field(
        ..., description="Features to overlay (points or polygons)"
    )
    watershed: Feature[MultiPolygon, dict] = Field(
        ..., description="Watershed boundary polygon to test against"
    )


class OverlayResult(BaseModel):
    """Single feature with its overlay classification."""

    feature: Feature
    within_watershed: bool
    intersection_pct: float | None = Field(
        None, description="Percent of feature area within watershed (for polygon features)"
    )


class OverlayResponse(BaseModel):
    """Response containing overlay results for all submitted features."""

    total_features: int
    within_count: int
    outside_count: int
    results: list[OverlayResult]
