"""SQLAlchemy ORM models — mirrors the live PostGIS schema exactly."""

import enum
import uuid
from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    ARRAY,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from watershediq.db import Base


class Flowline(Base):
    """NHDPlus flowline segment cached from NLDI."""

    __tablename__ = "flowlines"

    comid: Mapped[int] = mapped_column(Integer, primary_key=True)
    geom: Mapped[str] = mapped_column(
        Geometry("LINESTRING", srid=4326), nullable=False
    )
    huc8: Mapped[str] = mapped_column(String(8), nullable=False)
    upstream_comids: Mapped[list[int] | None] = mapped_column(
        ARRAY(Integer), nullable=True
    )
    downstream_comid: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stream_order: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stream_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    lengthkm: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    cached_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=text("now()")
    )


class WatershedBoundary(Base):
    """Watershed Boundary Dataset polygon cached from WBD/NLDI."""

    __tablename__ = "watershed_boundaries"

    huc_code: Mapped[str] = mapped_column(String(12), primary_key=True)
    huc_level: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    geom: Mapped[str] = mapped_column(
        Geometry("MULTIPOLYGON", srid=4326), nullable=False
    )
    name: Mapped[str | None] = mapped_column(Text, nullable=True)
    area_sq_km: Mapped[float | None] = mapped_column(Numeric(12, 4), nullable=True)
    cached_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=text("now()")
    )


class GageCache(Base):
    """USGS gage location and latest observation values."""

    __tablename__ = "gage_cache"

    site_no: Mapped[str] = mapped_column(String(15), primary_key=True)
    site_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    geom: Mapped[str] = mapped_column(
        Geometry("POINT", srid=4326), nullable=False
    )
    comid: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("flowlines.comid"), nullable=True
    )
    latest_discharge_cfs: Mapped[float | None] = mapped_column(
        Numeric(12, 4), nullable=True
    )
    latest_gage_height_ft: Mapped[float | None] = mapped_column(
        Numeric(8, 4), nullable=True
    )
    latest_water_temp_c: Mapped[float | None] = mapped_column(
        Numeric(6, 2), nullable=True
    )
    flood_stage: Mapped[str | None] = mapped_column(String(10), nullable=True)
    observation_time: Mapped[datetime | None] = mapped_column(nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=text("now()")
    )


class DemTileIndex(Base):
    """STAC catalog DEM tile reference for delineation."""

    __tablename__ = "dem_tile_index"

    tile_id: Mapped[str] = mapped_column(Text, primary_key=True)
    stac_collection: Mapped[str] = mapped_column(Text, nullable=False)
    resolution_m: Mapped[float] = mapped_column(Numeric(8, 4), nullable=False)
    bbox: Mapped[str] = mapped_column(
        Geometry("POLYGON", srid=4326), nullable=False
    )
    asset_href: Mapped[str] = mapped_column(Text, nullable=False)
    cached_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=text("now()")
    )


class ScenarioStatus(enum.Enum):
    """Postgres enum for scenario lifecycle states."""

    draft = "draft"
    running = "running"
    complete = "complete"
    failed = "failed"


class ScenarioState(Base):
    """User-created scenario with geometry, parameters, and results."""

    __tablename__ = "scenario_state"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_geom: Mapped[str | None] = mapped_column(
        Geometry("POLYGON", srid=4326), nullable=True
    )
    parameters: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    status: Mapped[ScenarioStatus] = mapped_column(
        Enum(ScenarioStatus, name="scenario_status", create_type=False),
        nullable=False,
        server_default=text("'draft'::scenario_status"),
    )
    results: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=text("now()")
    )


class CacheMetadata(Base):
    """Tracks cache freshness for data-broker fetch operations."""

    __tablename__ = "cache_metadata"

    cache_key: Mapped[str] = mapped_column(Text, primary_key=True)
    cache_type: Mapped[str] = mapped_column(Text, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=text("now()")
    )
    expires_at: Mapped[datetime] = mapped_column(nullable=False)
    record_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
