# DL-001: Modular Monolith + Isolated Sidecars

**Date:** 2026-03-25
**Status:** Accepted
**Author:** Chris Lyons

## Context

WatershedIQ requires multiple functional domains (hydro analysis, data brokering,
scenario modeling, DEM computation, AI integration). The initial pitch proposed six
microservices, but the project is maintained by a single developer.

## Decision

Use a modular monolith for the core API (hydro-engine, data-broker, scenario-engine as
internal Python modules in one FastAPI process) with two isolated sidecars: compute-worker
(Celery, for CPU-bound DEM ops) and ai-engine (optional FastAPI, for BYOK LLM).

## Alternatives Considered

- **Full microservices (6 services)** — Rejected. Operational overhead of 6+ independent
  services with versioned inter-service APIs is unsustainable for a solo developer. The
  benefits (independent scaling, team ownership) don't apply.
- **Pure monolith (everything in one process)** — Rejected. DEM delineation is CPU-bound
  and blocks the async event loop. AI engine needs independent deployment for compliance
  (CIO-126) and optional enablement.

## Consequences

- Clean module boundaries inside the monolith allow future extraction if scaling demands it.
- Two WebSocket/HTTP hops (AI engine → core API) instead of direct DB access for AI.
- Single database connection pool shared across hydro/data/scenario modules.
