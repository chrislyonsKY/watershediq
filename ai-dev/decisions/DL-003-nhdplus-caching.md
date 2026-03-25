# DL-003: Hybrid NHDPlus Caching Strategy

**Date:** 2026-03-25
**Status:** Accepted
**Author:** Chris Lyons

## Context

The national NHDPlus dataset contains ~2.7M flowlines. Loading it all upfront is a
significant data management commitment. On-demand NLDI calls have latency.

## Decision

Hybrid cache: NLDI on-demand with PostGIS persistence. Cache granularity is HUC8 — when
any flowline in a HUC8 is requested, fetch and cache the entire HUC8 network. Pre-seed
the top 20 major US watersheds at first deployment.

## Alternatives Considered

- **Full pre-load** — Rejected. Large upfront ETL, storage cost, and maintenance burden
  for regions that may never be accessed.
- **Pure on-demand (no cache)** — Rejected. Repeated NLDI calls for the same region waste
  bandwidth and add latency. NLDI availability becomes a single point of failure.

## Consequences

- First access to any HUC8 pays a cold-start penalty (NLDI round-trip).
- Popular regions (pre-seeded) have instant response.
- PostGIS storage grows organically based on actual usage patterns.
- Cache invalidation strategy needed (TTL-based, 7-day default for flowline geometry).
