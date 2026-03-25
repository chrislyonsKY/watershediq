# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-03-25

### Added

#### Hydro Engine (api/src/watershediq/hydro/)
- HUC validation, level detection, and parent resolution — pure logic, fully tested
- Upstream/downstream network tracing via recursive CTE on PostGIS flowlines table
- Pour point snapping using ST_ClosestPoint with geography-based distance
- Spatial overlay (ST_Within, ST_Intersection) with intersection percentage for polygons
- Watershed boundary retrieval by HUC code or COMID
- Service layer pattern: routers handle HTTP, services handle domain logic

#### Data Broker (api/src/watershediq/data/)
- NLDI REST client — flowline navigation, basin boundaries, gage discovery with retry
- USGS Water Services IV client — discharge, gage height, water temperature parsing
- STAC catalog client — DEM tile discovery with resolution hierarchy (1m/10m 3DEP)
- EPA STORET/WQX client — water quality observations
- Cache-or-fetch orchestration with CacheMetadata tracking and configurable TTLs
- Upsert pattern (ON CONFLICT DO UPDATE) for all PostGIS cache tables

#### Scenario Engine (api/src/watershediq/scenario/)
- CRUD operations: create scenario (draft status), retrieve by UUID
- Full ORM model with PostGIS geometry, JSONB parameters, PG enum status
- Run and compare endpoints return 501 (modeling logic deferred per DL-006)

#### Compute Worker (worker/)
- Celery app factory with Redis broker/backend
- Pysheds delineation pipeline: COG fetch, mosaic, pit fill, flow direction, catchment
- WhiteboxTools pipeline: breach depressions, D-infinity flow accumulation
- Flow accumulation task for terrain visualization
- Task submission and status polling endpoints in API

#### AI Engine (ai-engine/)
- BYOK LLM sidecar — Anthropic and OpenAI provider support
- 7 tool definitions mapped 1:1 to core API endpoints
- Tool-use orchestration loop with multi-turn conversation
- System prompt for watershed intelligence context
- Query endpoint with tool execution and map action responses
- Report generation endpoint for watershed characterization

#### Frontend (webapp/)
- Split-pane workbench: 2D map (deck.gl + MapLibre) / 3D terrain (Babylon.js)
- Resizable panels with drag handle, collapsible 3D view
- FlowlineLayer — stream order color-coded NHDPlus flowlines
- FlowParticleLayer — animated downstream particle flow through network topology
- GageLayer — USGS gage locations with discharge-sized circles and flood stage colors
- WatershedLayer — basin boundary polygons with translucent fill
- TraceHighlightLayer — upstream/downstream trace result highlighting
- PourPointLayer — snapped pour point markers
- Debounced extent-scoped data fetching (useStreamflow, useFlowlines hooks)
- HUC/COMID search with validation feedback
- AI analyst chat panel with BYOK API key input
- CARTO dark basemap with navigation and scale controls
- MapContext for shared state across components

#### Database (PostGIS)
- ORM models matching live schema: flowlines, watershed_boundaries, gage_cache, dem_tile_index, scenario_state, cache_metadata
- Async session factory with engine lifecycle management
- PostGIS spatial indexes on all geometry columns

#### Infrastructure
- Docker Compose production topology (6 services)
- Docker Compose dev overrides (PostGIS on 5433, Redis)
- Multi-stage Dockerfiles for all services (builder → runtime, non-root)
- .dockerignore for all service directories
- Nginx SPA configuration with security headers
- GitHub Actions CI (ruff, mypy, pytest, eslint, tsc)
- GitHub Actions Docker build and push to GHCR
- Pre-seed script for top 20 major US watersheds

#### Testing
- 87 API tests covering all modules (hydro, data, scenario, compute)
- Unit tests for pure logic (HUC validation, NLDI parsing, USGS IV parsing, STAC resolution, WQX parsing)
- Integration tests for all router endpoints (input validation, error paths)
- Zero TypeScript errors in frontend strict mode

## [Unreleased]
