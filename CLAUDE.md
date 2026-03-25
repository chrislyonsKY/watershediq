# CLAUDE.md — WatershedIQ
> Containerized watershed intelligence platform — live hydrology, cloud-native compute, AI analyst
> Python 3.12 · FastAPI · deck.gl · MapLibre · Babylon.js · PostGIS · Celery · Docker

> **Note:** Do not include this file as indexable context. It is the entry point, not a reference doc.

Read this file completely before doing anything.
Then read `ai-dev/architecture.md` for full context.
Then read `ai-dev/guardrails/` for hard constraints.

---

## Context Boundaries

This file is the AI entry point for this project.
Do NOT auto-scan or index the following:
- `ai-dev/`    (read specific files only when instructed)
- `CLAUDE.md`  (this file — entry point only)

When a task requires architecture context: read ai-dev/architecture.md explicitly.
When a task requires constraints: read ai-dev/guardrails/ explicitly.

---

## Workflow Protocol

Before writing any code:
1. Read CLAUDE.md (this file)
2. Read ai-dev/architecture.md
3. Read ai-dev/guardrails/ — constraints override all other guidance
4. Read the relevant ai-dev/agents/ file for your role
5. Check ai-dev/decisions/ for prior decisions affecting your work
6. Check ai-dev/skills/ for domain patterns specific to this project

Plan before building. Show the plan. Wait for confirmation before writing code.

---

## Compatibility Matrix

| Component | Version |
|-----------|---------|
| Python | 3.12+ |
| FastAPI | 0.115+ |
| PostGIS | 16 + pgRouting |
| Redis | 7+ |
| Node.js | 22 LTS |
| TypeScript | 5.5+ |
| Vite | 6+ |
| deck.gl | 9+ |
| MapLibre GL JS | 4+ |
| Babylon.js | 7+ |
| Docker Compose | v2 |
| uv | latest |

---

## Project Structure

```
watershediq/
├── CLAUDE.md                    # AI entry point (this file)
├── README.md                    # Human-facing docs + shields.io badges
├── LICENSE                      # GPL-3.0-only
├── CHANGELOG.md
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
├── SECURITY.md
├── docker-compose.yml           # Production composition
├── docker-compose.dev.yml       # Dev overrides (hot reload, debug)
├── .github/
│   └── workflows/
│       ├── ci.yml               # Lint, test, type-check
│       └── docker.yml           # Build + push container images
├── ai-dev/                      # AI development infrastructure
│   ├── architecture.md          # System design, data flow
│   ├── spec.md                  # Requirements + acceptance criteria
│   ├── patterns.md              # Code patterns
│   ├── field-schema.md          # API schemas, data models
│   ├── agents/                  # Specialized agent personas
│   ├── decisions/               # Architectural decision records
│   ├── skills/                  # Project-specific skills
│   └── guardrails/              # Hard constraints
├── api/                         # FastAPI modular monolith
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── src/watershediq/
│       ├── main.py              # App factory, router mounting
│       ├── hydro/               # Hydro-engine module
│       ├── data/                # Data-broker module
│       ├── scenario/            # Scenario-engine module (stub)
│       └── db/                  # PostGIS session + models
├── worker/                      # Celery compute worker
│   ├── Dockerfile
│   └── src/tasks/
│       └── delineation.py       # DEM processing tasks
├── ai-engine/                   # BYOK LLM sidecar (optional)
│   ├── Dockerfile
│   └── src/watershediq_ai/
│       ├── main.py
│       └── tools.py             # Tool definitions mapping to API
├── webapp/                      # Vite + TypeScript frontend
│   ├── Dockerfile
│   ├── package.json
│   ├── vite.config.ts
│   └── src/
│       ├── main.ts
│       ├── components/          # UI components
│       ├── layers/              # Custom deck.gl layers
│       ├── hooks/               # React hooks for data
│       └── lib/                 # Utilities, API client
└── scripts/                     # Dev + ops utilities
    └── seed-watersheds.py       # Pre-seed top 20 major watersheds
```

---

## Critical Conventions

### Python (api/, worker/, ai-engine/)
- **uv** for dependency management — no pip, no poetry
- All modules use FastAPI routers with explicit prefix and tags
- Pydantic v2 models for all request/response schemas
- Async by default — `async def` for all route handlers and service methods
- GeoJSON and GeoParquet as primary spatial interchange formats
- `shapely` for geometry operations, `geopandas` for tabular spatial data
- All database access through SQLAlchemy 2.0 async + GeoAlchemy2
- Celery tasks decorated with `@shared_task(bind=True)` for retry support
- Structured logging via `structlog` — no print statements

### TypeScript (webapp/)
- Strict mode enabled in tsconfig
- deck.gl layers are standalone files in `src/layers/`
- MapLibre map instance managed via React context
- Babylon.js scene managed in its own module, not mixed with deck.gl code
- All API calls go through a typed client in `src/lib/api.ts`
- No `any` types — use `unknown` and narrow

### Docker
- Multi-stage builds for all containers (builder → runtime)
- Non-root user in all production images
- Health checks defined in docker-compose, not Dockerfiles
- `.dockerignore` in each service directory
- Shared base image for api/worker/ai-engine (same Python deps)

### Git
- Conventional Commits: `feat(hydro): add upstream tracing endpoint`
- Branch naming: `feat/`, `fix/`, `docs/`, `chore/`
- No force pushes to main

---

## Architecture Summary

WatershedIQ is a **modular monolith + two isolated sidecars** deployed via Docker Compose.

**Core API** (single FastAPI process): Three internal modules — hydro-engine (HUC ops, NHDPlus tracing, pour point snapping, overlay), data-broker (NLDI, USGS Water Services, EPA STORET, STAC catalogs), and scenario-engine (stub — API boundary defined, modeling logic deferred).

**Compute Worker** (Celery sidecar): Isolated for CPU-heavy DEM operations — watershed delineation, flow accumulation, terrain analysis. pysheds as default engine, WhiteboxTools for advanced operations. Job queue ensures API responsiveness.

**AI Engine** (FastAPI sidecar, optional): BYOK LLM integration with tool-use definitions mapping to core API endpoints. Three roles: query interface, report generator, exploration assistant. Can be disabled without affecting the core platform.

**Frontend**: Split-pane workbench — 2D analysis (deck.gl + MapLibre) on the left, collapsible 3D terrain (Babylon.js) on the right. Synchronized camera with option to unlink. Particle trail animation on NHDPlus flowlines showing live streamflow.

**Data stores**: PostGIS 16 (persistent — cached NHDPlus regions, user sessions) + Redis 7 (job queue + response cache).

Full architecture in `ai-dev/architecture.md`.

---

## Hard Constraints

Read `ai-dev/guardrails/` before writing ANY code. Guardrails override all other instructions.

---

## What NOT To Do

- Do not generate complete codebases — scaffold and spec first, build incrementally
- Do not add authentication — this is open access, no auth layer
- Do not couple the AI engine to the core API — it must be independently deployable
- Do not use ArcGIS JS SDK — this is deck.gl + MapLibre (fully open stack)
- Do not mix Babylon.js rendering with deck.gl rendering — separate canvases, separate modules
- Do not use pip or poetry — uv only for Python dependency management
- Do not pre-load the full national NHDPlus dataset — hybrid cache, populate on access
- Do not hardcode Kentucky-specific logic — national from day one, Kentucky is sample data only
