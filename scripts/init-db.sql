-- WatershedIQ — PostGIS schema initialization
-- Runs on first container startup via docker-entrypoint-initdb.d

CREATE EXTENSION IF NOT EXISTS postgis;

-- ── NHDPlus Flowline Cache ────────────────────────────────────────

CREATE TABLE IF NOT EXISTS flowlines (
    comid           INTEGER PRIMARY KEY,
    geom            GEOMETRY(LineString, 4326) NOT NULL,
    huc8            VARCHAR(8) NOT NULL,
    upstream_comids INTEGER[],
    downstream_comid INTEGER,
    stream_order    INTEGER,
    stream_name     TEXT,
    lengthkm        NUMERIC(10, 4),
    cached_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_flowlines_geom ON flowlines USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_flowlines_huc8 ON flowlines (huc8);
CREATE INDEX IF NOT EXISTS idx_flowlines_downstream ON flowlines (downstream_comid);

-- ── Watershed Boundary Cache ──────────────────────────────────────

CREATE TABLE IF NOT EXISTS watershed_boundaries (
    huc_code    VARCHAR(12) PRIMARY KEY,
    huc_level   SMALLINT NOT NULL,
    geom        GEOMETRY(MultiPolygon, 4326) NOT NULL,
    name        TEXT,
    area_sq_km  NUMERIC(12, 4),
    cached_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_wbd_geom ON watershed_boundaries USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_wbd_level ON watershed_boundaries (huc_level);

-- ── USGS Gage Cache ───────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS gage_cache (
    site_no             VARCHAR(15) PRIMARY KEY,
    site_name           TEXT,
    geom                GEOMETRY(Point, 4326) NOT NULL,
    comid               INTEGER REFERENCES flowlines(comid),
    latest_discharge_cfs NUMERIC(12, 4),
    latest_gage_height_ft NUMERIC(8, 4),
    latest_water_temp_c  NUMERIC(6, 2),
    flood_stage         VARCHAR(10),
    observation_time    TIMESTAMPTZ,
    fetched_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_gage_geom ON gage_cache USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_gage_comid ON gage_cache (comid);

-- ── DEM Tile Index ────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS dem_tile_index (
    tile_id         TEXT PRIMARY KEY,
    stac_collection TEXT NOT NULL,
    resolution_m    NUMERIC(8, 4) NOT NULL,
    bbox            GEOMETRY(Polygon, 4326) NOT NULL,
    asset_href      TEXT NOT NULL,
    cached_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_dem_bbox ON dem_tile_index USING GIST (bbox);
CREATE INDEX IF NOT EXISTS idx_dem_resolution ON dem_tile_index (resolution_m);

-- ── Scenario State ────────────────────────────────────────────────

CREATE TYPE scenario_status AS ENUM ('draft', 'running', 'complete', 'failed');

CREATE TABLE IF NOT EXISTS scenario_state (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT NOT NULL,
    description     TEXT,
    input_geom      GEOMETRY(Polygon, 4326),
    parameters      JSONB NOT NULL DEFAULT '{}',
    status          scenario_status NOT NULL DEFAULT 'draft',
    results         JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_scenario_geom ON scenario_state USING GIST (input_geom);
CREATE INDEX IF NOT EXISTS idx_scenario_status ON scenario_state (status);

-- ── Cache Metadata ────────────────────────────────────────────────
-- Tracks which HUC8 regions have been fully cached from NLDI

CREATE TABLE IF NOT EXISTS cache_metadata (
    cache_key   TEXT PRIMARY KEY,
    cache_type  TEXT NOT NULL,  -- 'huc8_flowlines', 'wbd', 'dem_coverage'
    fetched_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at  TIMESTAMPTZ NOT NULL,
    record_count INTEGER
);
