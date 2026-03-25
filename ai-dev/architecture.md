# WatershedIQ — Architecture

## System Overview

WatershedIQ is a containerized watershed intelligence platform that unifies hydrologic
analysis, live observation data, cloud-native DEM processing, and AI-assisted exploration
into a single web application. It supersedes the `watershedtools` R package, porting its
core operations to a Python/TypeScript stack with a Docker-native deployment model.

The architecture follows a **modular monolith + isolated sidecars** pattern: one FastAPI
process hosts three internal modules (hydro-engine, data-broker, scenario-engine), while
the compute worker and AI engine run as independent containers with clear API boundaries.

---

## Container Topology

```
┌─────────────────────────────────────────────────────────┐
│  docker-compose.yml                                      │
│                                                           │
│  ┌──────────┐  ┌──────────────┐  ┌────────────────────┐ │
│  │ webapp   │  │  api         │  │  ai-engine         │ │
│  │ Vite+TS  │  │  FastAPI     │  │  FastAPI (optional) │ │
│  │ deck.gl  │  │  monolith    │  │  BYOK LLM          │ │
│  │ MapLibre │  │              │  │  tool-use           │ │
│  │ Babylon  │  │  ┌─────────┐ │  └─────────┬──────────┘ │
│  └────┬─────┘  │  │ hydro   │ │            │            │
│       │        │  │ data    │ │            │            │
│       │        │  │ scenario│ │  ┌─────────┴──────────┐ │
│       │        │  └─────────┘ │  │  compute-worker    │ │
│       │        └──────┬───────┘  │  Celery             │ │
│       │               │         │  pysheds + WBT       │ │
│       │               │         └─────────┬────────────┘ │
│  ┌────┴───────────────┴───────────────────┴────────────┐ │
│  │              PostGIS 16  +  Redis 7                  │ │
│  └──────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
```

### Container Descriptions

| Container | Image Base | Port | Purpose |
|-----------|-----------|------|---------|
| `webapp` | node:22-slim | 5173 | Vite dev server / nginx production static |
| `api` | python:3.12-slim | 8000 | FastAPI monolith (hydro + data + scenario) |
| `compute-worker` | python:3.12-slim | — | Celery worker, no exposed port |
| `ai-engine` | python:3.12-slim | 8001 | Optional BYOK LLM sidecar |
| `postgis` | postgis/postgis:16-3.4 | 5432 | PostGIS + pgRouting |
| `redis` | redis:7-alpine | 6379 | Job queue + response cache |

### Why This Topology

**Why not full microservices?** The hydro-engine, data-broker, and scenario-engine share
the same database connection pool, the same spatial libraries, and the same Pydantic
models. Splitting them into separate containers adds network hops, deployment complexity,
and serialization overhead with no benefit for a single-developer project. Clean module
boundaries inside the monolith allow extraction later if needed.

**Why isolate the compute worker?** DEM delineation is CPU-bound and unpredictable in
duration (seconds for small AOIs, minutes for large). Running it in-process blocks the
async event loop. Celery + Redis gives job queuing, retry, and status polling for free.

**Why isolate the AI engine?** Compliance (CIO-126 governance), deployment flexibility
(disable without touching core), and independent release cadence. The AI engine calls the
core API over HTTP — it has no direct database access.

---

## API Module Design

### hydro-engine (`api/src/watershediq/hydro/`)

Ports every operation from the `watershedtools` R package plus network-aware extensions.

| Endpoint | Method | Description | R Package Equivalent |
|----------|--------|-------------|---------------------|
| `/hydro/huc/validate` | POST | Validate HUC code format and existence | `validate_huc()` |
| `/hydro/huc/level` | GET | Return HUC level (2/4/6/8/10/12) | `huc_level()` |
| `/hydro/huc/parent` | GET | Truncate to coarser HUC level | `parent_huc()` |
| `/hydro/watershed` | GET | Retrieve basin boundary via NLDI | `get_watershed()` |
| `/hydro/trace/upstream` | POST | Walk upstream through NHDPlus network | `trace_upstream()` |
| `/hydro/trace/downstream` | POST | Walk downstream through NHDPlus network | `trace_downstream()` |
| `/hydro/snap` | POST | Snap point to nearest flowline | `snap_pour_point()` |
| `/hydro/overlay` | POST | Spatial join features to watershed polygons | `overlay_features()` |

**NHDPlus network storage**: Hybrid caching. First request for a region hits NLDI,
stores flowlines + topology in PostGIS. Subsequent requests serve from cache. Cache
keyed by HUC8 — when any flowline in a HUC8 is requested, the entire HUC8 network is
fetched and cached.

**Pre-seeded watersheds**: The top 20 major US watersheds are pre-loaded at first
deployment via `scripts/seed-watersheds.py`. This eliminates cold-start latency for the
most commonly accessed regions.

### data-broker (`api/src/watershediq/data/`)

Abstracts all external data sources behind a unified interface.

| Source | API | Data Returned | Cache TTL |
|--------|-----|---------------|-----------|
| NLDI | USGS NLDI REST | Flowlines, basin boundaries, COMIDs | 7 days |
| USGS Water Services | Instantaneous Values REST | Streamflow, gage height, temperature | 5 minutes |
| WBD | USGS WBD REST | Watershed boundary polygons | 30 days |
| STAC Catalogs | 3DEP, KyFromAbove | COG DEM tile references | 24 hours |
| EPA STORET | WQX REST | Water quality observations | 1 hour |

**USGS live data strategy**: Extent-scoped. When the frontend viewport changes, it sends
the bounding box + upstream COMID set. The data-broker fetches instantaneous values only
for gages within that extent. Redis caches responses with 5-minute TTL to avoid hammering
the USGS API during rapid pan/zoom.

**DEM resolution hierarchy**: When a delineation is requested, the data-broker selects
the best available DEM:
1. KyFromAbove 5ft DEM (Kentucky only, via STAC)
2. 3DEP 1-meter (where available, via STAC)
3. 3DEP 1/3 arc-second (~10m, full CONUS, via STAC)

Selection is automatic based on AOI location and coverage. No user intervention required.

### scenario-engine (`api/src/watershediq/scenario/`)

**Status: Stub.** API boundary and schema defined. Modeling logic deferred until the
use case crystallizes through real user interaction.

| Endpoint | Method | Description | Status |
|----------|--------|-------------|--------|
| `/scenario/create` | POST | Create a new scenario with geometry + parameters | Schema only |
| `/scenario/{id}` | GET | Retrieve scenario state and results | Schema only |
| `/scenario/{id}/run` | POST | Execute scenario computation | Returns 501 |
| `/scenario/{id}/compare` | GET | Diff scenario vs. baseline | Returns 501 |

The module exists so that AI agents and frontend code can be written against the
interface. When modeling logic is added, no API contract changes are needed.

---

## Frontend Architecture

### Layout

Split-pane workbench:
- **Left panel (default full-width)**: 2D analytical map — deck.gl + MapLibre GL JS
- **Right panel (collapsible)**: 3D terrain view — Babylon.js
- Panels resize via drag handle. 3D panel defaults to collapsed; opens on user action.

### Camera Synchronization

The 2D (MapLibre) and 3D (Babylon.js) panels share a synchronized viewstate:
- Pan/zoom on either panel updates the other
- User can "unlink" cameras for independent navigation
- Sync is extent-based (bounding box), not bearing/pitch (3D has independent orbit)

### deck.gl Layers

| Layer | Type | Purpose |
|-------|------|---------|
| `FlowlineLayer` | Custom PathLayer extension | NHDPlus flowlines, color-coded by attribute |
| `FlowParticleLayer` | Custom TripsLayer adaptation | Animated particles moving downstream |
| `GageLayer` | IconLayer + TextLayer | USGS gage locations with live values |
| `WatershedLayer` | GeoJsonLayer | Basin boundary polygons (fill + outline) |
| `PourPointLayer` | ScatterplotLayer | Snapped pour points |
| `TraceHighlightLayer` | PathLayer | Highlighted upstream/downstream trace results |

**FlowParticleLayer**: The signature visualization. Particles spawn at headwater COMIDs
and propagate downstream through the network topology. Speed maps to streamflow velocity.
Density maps to discharge volume. Color maps to a user-selectable attribute (stage,
temperature, quality). Built as a custom deck.gl layer extending TripsLayer, with the
network graph driving particle spawn/merge logic at confluences.

### Babylon.js 3D View

Reuses KyRelief's proven terrain pipeline:
1. **Terrain mesh**: Delatin algorithm on COG DEM tiles, with LOD based on camera distance
2. **Tile cache**: Processed mesh tiles cached to avoid re-triangulation
3. **Layer rendering** (phased):
   - **Phase 1 (launch)**: Draped flowlines + flow particles on terrain surface
   - **Phase 2**: Watershed boundary extrusion (translucent vertical walls on drainage divides)
   - **Phase 3**: Cross-section slicing (user draws transect, terrain cut-away renders)

**Performance budget**: Babylon.js scene lazy-initializes on first 3D panel expand.
Static thumbnail shown until user interacts. Two WebGL contexts (deck.gl + Babylon.js)
require GPU-aware LOD to maintain 30fps on integrated graphics.

---

## Data Model (PostGIS)

### Core Tables

```
flowlines
  - comid (INTEGER, PK)
  - geom (GEOMETRY, LineString, SRID 4326)
  - huc8 (VARCHAR(8), indexed)
  - upstream_comids (INTEGER[])
  - downstream_comid (INTEGER)
  - stream_order (INTEGER)
  - lengthkm (NUMERIC)
  - cached_at (TIMESTAMPTZ)

watershed_boundaries
  - huc_code (VARCHAR(12), PK)
  - huc_level (SMALLINT)
  - geom (GEOMETRY, MultiPolygon, SRID 4326)
  - name (TEXT)
  - cached_at (TIMESTAMPTZ)

gage_cache
  - site_no (VARCHAR(15), PK)
  - geom (GEOMETRY, Point, SRID 4326)
  - comid (INTEGER, FK → flowlines)
  - latest_discharge_cfs (NUMERIC)
  - latest_gage_height_ft (NUMERIC)
  - observation_time (TIMESTAMPTZ)
  - fetched_at (TIMESTAMPTZ)

dem_tile_index
  - tile_id (TEXT, PK)
  - stac_collection (TEXT)
  - resolution_m (NUMERIC)
  - bbox (GEOMETRY, Polygon, SRID 4326)
  - asset_href (TEXT)
  - cached_at (TIMESTAMPTZ)

scenario_state
  - id (UUID, PK)
  - name (TEXT)
  - input_geom (GEOMETRY, Polygon, SRID 4326)
  - parameters (JSONB)
  - status (ENUM: draft, running, complete, failed)
  - results (JSONB, nullable)
  - created_at (TIMESTAMPTZ)
  - updated_at (TIMESTAMPTZ)
```

---

## External API Dependencies

| API | Base URL | Auth | Rate Limit |
|-----|----------|------|------------|
| USGS NLDI | https://labs.waterdata.usgs.gov/api/nldi/ | None | Unspecified (be polite) |
| USGS Water Services | https://waterservices.usgs.gov/nwis/iv/ | None | ~100 req/min guidance |
| WBD | https://hydro.nationalmap.gov/arcgis/rest/services/wbd/ | None | Unspecified |
| 3DEP STAC | https://planetarycomputer.microsoft.com/api/stac/v1 | None | Generous |
| EPA STORET | https://www.waterqualitydata.us/ | None | Unspecified |

All external calls go through the data-broker module. Retry with exponential backoff
on 429/5xx. Redis caching at configured TTLs. Circuit breaker pattern if an upstream
API is consistently failing — degrade gracefully, serve stale cache with warning.

---

## AI Engine Design

The AI engine is a standalone FastAPI service that calls the core API over HTTP.
It has **no direct database access**.

### Tool Definitions

Each tool maps 1:1 to a core API endpoint:

| Tool Name | Maps To | Description |
|-----------|---------|-------------|
| `validate_huc` | `POST /hydro/huc/validate` | Check HUC codes |
| `trace_upstream` | `POST /hydro/trace/upstream` | Walk upstream from COMID |
| `trace_downstream` | `POST /hydro/trace/downstream` | Walk downstream |
| `get_watershed` | `GET /hydro/watershed` | Retrieve basin boundary |
| `get_streamflow` | `GET /data/usgs/iv` | Current streamflow for gages |
| `get_water_quality` | `GET /data/storet/results` | Water quality observations |
| `delineate_watershed` | `POST /compute/delineate` | On-the-fly DEM delineation |

### BYOK Architecture

- User provides their own LLM API key (Anthropic, OpenAI, etc.)
- Key stored in browser session only — never persisted server-side
- AI engine proxies requests to the chosen provider
- System prompt + tool definitions are server-side; user key provides the model

### Three Modes

1. **Query interface**: User asks a natural language question → AI orchestrates tool
   calls → returns structured answer with map actions
2. **Report generator**: User selects an AOI → AI generates a watershed characterization
   report (HUC info, gage data, water quality summary, land use)
3. **Exploration assistant**: AI proactively suggests follow-up analyses based on what
   the user is looking at ("I see you're looking at Elkhorn Creek — there are 3 KPDES
   permits upstream with recent violations")
