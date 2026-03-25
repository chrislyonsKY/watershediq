"""Data-broker Pydantic models — schemas for external data source responses."""

from datetime import datetime

from geojson_pydantic import Feature, FeatureCollection, Point
from pydantic import BaseModel, Field


class GageObservation(BaseModel):
    """Single instantaneous observation from a USGS gage."""

    site_no: str
    site_name: str
    discharge_cfs: float | None = None
    gage_height_ft: float | None = None
    water_temp_c: float | None = None
    observation_time: datetime
    flood_stage: str | None = Field(
        None,
        description="Flood stage classification: normal, action, minor, moderate, major",
    )


class StreamflowResponse(BaseModel):
    """Response containing instantaneous streamflow for requested gages."""

    gage_count: int
    observations: list[GageObservation]
    cached: bool = Field(False, description="True if served from Redis cache")
    cache_age_seconds: float | None = None


class GageResponse(BaseModel):
    """Response containing gage locations as GeoJSON."""

    gage_count: int
    gages: FeatureCollection


class DemTileInfo(BaseModel):
    """Metadata for a single DEM tile from STAC."""

    tile_id: str
    collection: str
    resolution_m: float
    asset_href: str
    bbox: list[float] = Field(..., min_length=4, max_length=4)


class DemTileResponse(BaseModel):
    """Response containing best-available DEM tiles for an AOI."""

    resolution_selected: str = Field(
        ..., description="Human label: '5ft KyFromAbove', '1m 3DEP', '10m 3DEP'"
    )
    resolution_m: float
    tile_count: int
    tiles: list[DemTileInfo]


class WaterQualityObservation(BaseModel):
    """Single water quality observation from EPA STORET/WQX."""

    monitoring_location_id: str
    monitoring_location_name: str
    characteristic_name: str
    result_value: float | None
    result_unit: str | None
    sample_date: datetime
    location: Feature[Point, dict] | None = None


class WaterQualityResponse(BaseModel):
    """Response containing water quality observations."""

    observation_count: int
    observations: list[WaterQualityObservation]
    cached: bool = False
