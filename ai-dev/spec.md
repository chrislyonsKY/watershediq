# WatershedIQ — Specification

## Product Vision

WatershedIQ is a containerized, full-stack watershed intelligence platform that unifies
hydrologic network analysis, live observation data, cloud-native DEM processing, AI-assisted
exploration, and 3D terrain visualization. It replaces five or more disconnected tools
with a single web application backed by a composable API.

**Supersedes**: `watershedtools` (R package, GPL-3.0, chrislyonsKY/watershedtools)

---

## Non-Functional Requirements

| Attribute | Requirement |
|-----------|------------|
| License | GPL-3.0-only |
| Authentication | None — open access |
| Geographic scope | National (CONUS) from day one |
| Deployment | Any Docker host (docker-compose up) |
| Browser support | Latest Chrome, Firefox, Safari, Edge |
| Accessibility | WCAG 2.1 AA for all UI components |
| API format | REST + JSON/GeoJSON; GeoParquet for bulk exports |
| Offline support | None — requires network for external APIs |

---

## v1.0 Feature Requirements

### F1: HUC Operations

Port all HUC functions from `watershedtools`:

| ID | Feature | Acceptance Criteria |
|----|---------|-------------------|
| F1.1 | Validate HUC codes | Given a list of HUC strings, return boolean validity for each. Support HUC 2/4/6/8/10/12. |
| F1.2 | HUC level detection | Given a valid HUC, return its level. |
| F1.3 | Parent HUC resolution | Given a HUC and target level, return the parent. |
| F1.4 | Watershed boundary retrieval | Given a HUC code or COMID, return the basin boundary polygon via NLDI. |

### F2: Network Tracing

| ID | Feature | Acceptance Criteria |
|----|---------|-------------------|
| F2.1 | Upstream trace | Given a COMID, return all upstream flowlines as GeoJSON. Visualize as highlighted paths on the map. |
| F2.2 | Downstream trace | Given a COMID, return all downstream flowlines to the ocean/terminal. |
| F2.3 | Pour point snapping | Given a point geometry, snap to the nearest NHDPlus flowline and return the snapped point + COMID. |
| F2.4 | Feature overlay | Given a set of features (points/polygons) and a watershed boundary, return the spatial join. |

### F3: Live Streamflow

| ID | Feature | Acceptance Criteria |
|----|---------|-------------------|
| F3.1 | Extent-scoped gage fetch | When viewport changes, fetch USGS instantaneous values for gages in view + upstream network. |
| F3.2 | Gage display | Show gages on map with current discharge value. Color-code by flood stage (normal/action/minor/moderate/major). |
| F3.3 | Gage detail panel | Click a gage → show hydrograph (last 7 days), metadata, and links to USGS page. |
| F3.4 | Flow-mapped particles | Animated particles on flowlines with speed proportional to streamflow velocity at nearest gage. |

### F4: DEM Delineation

| ID | Feature | Acceptance Criteria |
|----|---------|-------------------|
| F4.1 | On-the-fly delineation | Given a pour point, delineate watershed from best-available COG DEM. Return boundary polygon. |
| F4.2 | DEM resolution auto-selection | System selects highest-resolution available DEM for the AOI without user intervention. |
| F4.3 | Job status polling | Delineation runs as a background task. Frontend polls for status and renders result on completion. |
| F4.4 | Flow accumulation overlay | Optional: display flow accumulation raster as a semi-transparent overlay on the map. |

### F5: Flow Visualization

| ID | Feature | Acceptance Criteria |
|----|---------|-------------------|
| F5.1 | Particle trail animation | Particles move downstream along NHDPlus flowlines. Continuous animation loop. |
| F5.2 | Speed mapping | Particle velocity proportional to streamflow at nearest gage. Static speed if no gage data. |
| F5.3 | Density mapping | Particle density proportional to discharge volume. High-flow rivers show more particles. |
| F5.4 | Color mapping | User-selectable attribute: stage class, temperature, water quality. |

### F6: 3D Terrain View

| ID | Feature | Acceptance Criteria |
|----|---------|-------------------|
| F6.1 | Terrain mesh rendering | Babylon.js renders DEM as triangulated mesh with LOD. Lazy-initialize on panel expand. |
| F6.2 | Draped flowlines | Flowlines rendered on terrain surface with same color-coding as 2D view. |
| F6.3 | Draped particles | Flow particle animation runs on 3D terrain surface. |
| F6.4 | Camera sync | 2D and 3D panels synchronized by extent. Toggle to unlink. |
| F6.5 | Collapsible panel | 3D panel collapsed by default. Expand via button. Drag handle to resize. |

### F7: AI Analyst (optional sidecar)

| ID | Feature | Acceptance Criteria |
|----|---------|-------------------|
| F7.1 | BYOK key management | User enters LLM API key in UI. Key stored in browser session only. |
| F7.2 | Natural language queries | User types question → AI orchestrates API tool calls → returns answer with map actions. |
| F7.3 | Report generation | User selects AOI → AI generates watershed characterization markdown report. |
| F7.4 | Exploration suggestions | AI panel suggests follow-up analyses based on current map state. |

### F8: Scenario Engine (stub)

| ID | Feature | Acceptance Criteria |
|----|---------|-------------------|
| F8.1 | API boundary defined | Endpoints exist, return proper schemas. POST /scenario/create accepts geometry + params. |
| F8.2 | 501 for unimplemented | POST /scenario/{id}/run and GET /scenario/{id}/compare return 501 Not Implemented. |
| F8.3 | Schema documented | OpenAPI docs include full scenario request/response schemas. |

---

## v1.0 Infrastructure Requirements

| ID | Feature | Acceptance Criteria |
|----|---------|-------------------|
| I1 | Docker Compose deployment | `docker compose up` starts all services, creates database, seeds data. |
| I2 | Pre-seeded watersheds | Top 20 major US watersheds loaded into PostGIS on first startup. |
| I3 | GitHub Actions CI | Lint + test + type-check on every PR. |
| I4 | Container image builds | GitHub Actions builds and tags Docker images on main branch push. |
| I5 | Health checks | All services expose /health. Compose depends_on uses health conditions. |

---

## Post-v1 Features (Backlog)

| Feature | Priority | Notes |
|---------|----------|-------|
| Watershed boundary extrusion (3D) | High | Translucent vertical walls on drainage divides |
| Cross-section slicing (3D) | Medium | User draws transect, terrain cut-away |
| Scenario engine implementation | Medium | Blocked on use case clarity |
| Background NHDPlus ingestion | Low | Full national cache instead of on-demand |
| MCP server exposure | Low | Expose API as MCP tools for AI agent integration |
| GeoParquet bulk export | Medium | Download trace/delineation results as GeoParquet |
| Mobile-responsive layout | Low | 2D only on mobile, no 3D panel |
