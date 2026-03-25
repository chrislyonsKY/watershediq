# WatershedIQ

![License](https://img.shields.io/badge/license-GPL--3.0-blue)
![Python](https://img.shields.io/badge/python-3.12+-3776AB?logo=python&logoColor=white)
![TypeScript](https://img.shields.io/badge/typescript-5.5+-3178C6?logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/fastapi-0.115+-009688?logo=fastapi&logoColor=white)
![Docker](https://img.shields.io/badge/docker-compose-2496ED?logo=docker&logoColor=white)
![deck.gl](https://img.shields.io/badge/deck.gl-9+-FF6D00)
![MapLibre](https://img.shields.io/badge/maplibre-4+-396CB2)
![PostGIS](https://img.shields.io/badge/postgis-16-336791?logo=postgresql&logoColor=white)
![Status](https://img.shields.io/badge/status-active--development-brightgreen)

> Containerized watershed intelligence platform — live hydrology, cloud-native compute, AI analyst, 3D terrain

## Overview

WatershedIQ unifies hydrologic network analysis, real-time USGS streamflow, on-the-fly
DEM watershed delineation, and AI-assisted exploration in a single Docker-native web
application. It supersedes the [`watershedtools`](https://github.com/chrislyonsKY/watershedtools)
R package, porting its operations to a Python/TypeScript stack with a composable API,
animated flow visualization, and a 3D terrain workbench.

## Features

- **HUC validation and hierarchy** — Validate codes, resolve parents, retrieve boundaries
- **NHDPlus network tracing** — Upstream/downstream traversal with animated particle flow visualization
- **Live streamflow** — Extent-scoped USGS gage data with flood stage color-coding
- **Cloud-native DEM delineation** — On-the-fly watershed delineation from COG DEMs (3DEP, KyFromAbove)
- **3D terrain view** — Babylon.js terrain with draped flowlines, synchronized with 2D analysis
- **AI analyst** — BYOK LLM integration for natural language queries, reports, and exploration (optional)
- **Composable API** — Every capability is a REST endpoint; the UI is one consumer

## Quick Start

### Prerequisites

- Docker + Docker Compose v2
- 4GB+ RAM available for containers

### Run

```bash
git clone https://github.com/chrislyonsKY/watershediq.git
cd watershediq

# Core platform (no AI engine)
docker compose up

# With AI engine
docker compose --profile ai up
```

Open http://localhost:5173

### Development

```bash
# Install API dependencies
cd api && uv sync

# Install frontend dependencies
cd webapp && npm install

# Start dev services (PostGIS + Redis)
docker compose -f docker-compose.dev.yml up -d

# Run API locally
cd api && uv run uvicorn watershediq.main:app --reload

# Run frontend locally
cd webapp && npm run dev
```

## Architecture

Split-pane workbench: 2D analysis (deck.gl + MapLibre) with a collapsible 3D terrain
panel (Babylon.js). Backend is a modular FastAPI monolith with isolated sidecars for
compute (Celery + pysheds/WhiteboxTools) and AI (BYOK LLM).

See [`ai-dev/architecture.md`](ai-dev/architecture.md) for the full system design.

## API

All operations are available as REST endpoints at `http://localhost:8000/docs` (OpenAPI).

| Module | Prefix | Description |
|--------|--------|-------------|
| Hydro | `/hydro` | HUC ops, network tracing, pour point snapping, overlay |
| Data | `/data` | NLDI, USGS streamflow, WBD, STAC, EPA STORET |
| Compute | `/compute` | DEM delineation, flow accumulation |
| Scenario | `/scenario` | Hypothetical impact modeling (stub) |

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Security

See [SECURITY.md](SECURITY.md) for reporting vulnerabilities.

## License

GPL-3.0-only — see [LICENSE](LICENSE) for details.

## Author

**Chris Lyons** — Kentucky Energy & Environment Cabinet, Division of Information Services, GIS Branch
