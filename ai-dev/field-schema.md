# WatershedIQ — Field Schema Reference

## API Endpoint Summary

### Hydro Engine (`/hydro`)

| Endpoint | Method | Request Body | Response |
|----------|--------|-------------|----------|
| `/hydro/huc/validate` | POST | `HucValidationRequest` | `HucValidationResponse` |
| `/hydro/huc/level` | GET | query: `huc` | `{level: int}` |
| `/hydro/huc/parent` | GET | query: `huc`, `target_level` | `{parent: str}` |
| `/hydro/watershed` | GET | query: `comid` or `huc` | `WatershedResponse` |
| `/hydro/trace/upstream` | POST | `TraceRequest` | `TraceResponse` |
| `/hydro/trace/downstream` | POST | `TraceRequest` | `TraceResponse` |
| `/hydro/snap` | POST | `SnapRequest` | `SnapResponse` |
| `/hydro/overlay` | POST | `OverlayRequest` | `OverlayResponse` |

### Data Broker (`/data`)

| Endpoint | Method | Query Params | Response |
|----------|--------|-------------|----------|
| `/data/usgs/iv` | GET | `site_nos`, `bbox`, `comids` | `StreamflowResponse` |
| `/data/usgs/gages` | GET | `bbox` | `GageResponse` |
| `/data/nldi/flowlines` | GET | `huc8` or `comid` | GeoJSON FeatureCollection |
| `/data/nldi/basin` | GET | `comid` | GeoJSON Feature |
| `/data/stac/dem` | GET | `bbox` | `DemTileResponse` |
| `/data/storet/results` | GET | `bbox`, `huc`, `site_id` | `WaterQualityResponse` |

### Compute (`/compute`)

| Endpoint | Method | Request Body | Response |
|----------|--------|-------------|----------|
| `/compute/delineate` | POST | `{longitude, latitude}` | `{task_id, status}` |
| `/compute/status/{task_id}` | GET | — | `{status, result?}` |

### Scenario (`/scenario`) — STUB

| Endpoint | Method | Request Body | Response | Status |
|----------|--------|-------------|----------|--------|
| `/scenario/create` | POST | `ScenarioCreateRequest` | `ScenarioCreateResponse` | Schema only |
| `/scenario/{id}` | GET | — | `ScenarioState` | Schema only |
| `/scenario/{id}/run` | POST | — | — | Returns 501 |
| `/scenario/{id}/compare` | GET | — | `ScenarioCompareResponse` | Returns 501 |

### AI Engine (port 8001, optional)

| Endpoint | Method | Request Body | Response |
|----------|--------|-------------|----------|
| `/query` | POST | `QueryRequest` | `QueryResponse` |
| `/report` | POST | `QueryRequest` | Markdown report |
| `/health` | GET | — | `{status, service}` |

---

## PostGIS Table Schemas

See `scripts/init-db.sql` for the authoritative DDL. Summary:

| Table | Primary Key | Geometry | Purpose |
|-------|------------|----------|---------|
| `flowlines` | `comid` (INT) | LineString 4326 | NHDPlus flowline cache |
| `watershed_boundaries` | `huc_code` (VARCHAR 12) | MultiPolygon 4326 | WBD boundary cache |
| `gage_cache` | `site_no` (VARCHAR 15) | Point 4326 | USGS gage locations + latest obs |
| `dem_tile_index` | `tile_id` (TEXT) | Polygon 4326 | STAC DEM tile coverage index |
| `scenario_state` | `id` (UUID) | Polygon 4326 | User-created scenarios |
| `cache_metadata` | `cache_key` (TEXT) | — | Tracks which regions are cached |

---

## External API Contracts

### USGS NLDI
- Base: `https://labs.waterdata.usgs.gov/api/nldi/linked-data`
- Flowlines: `GET /comid/{comid}/navigation/UT/flowlines?distance=9999`
- Basin: `GET /comid/{comid}/basin`
- Returns: GeoJSON FeatureCollection

### USGS Water Services (Instantaneous Values)
- Base: `https://waterservices.usgs.gov/nwis/iv/`
- Params: `format=json`, `sites=03289000`, `parameterCd=00060,00065`
- Parameter codes: 00060 = discharge (cfs), 00065 = gage height (ft), 00010 = temperature (°C)
- Returns: WaterML JSON

### STAC (3DEP / Planetary Computer)
- Base: `https://planetarycomputer.microsoft.com/api/stac/v1`
- Collection: `3dep-seamless` (1/3 arc-second), `3dep-lidar-dtm` (1m where available)
- Query: `POST /search` with bbox and collection filter
- Returns: STAC ItemCollection with COG asset HREFs

### EPA Water Quality Portal
- Base: `https://www.waterqualitydata.us/data/`
- Endpoint: `Result/search` with `bBox` or `huc` params
- Returns: CSV or JSON (WQX format)
