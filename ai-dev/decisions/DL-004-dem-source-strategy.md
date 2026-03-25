# DL-004: Best-Available DEM Auto-Selection

**Date:** 2026-03-25
**Status:** Accepted
**Author:** Chris Lyons

## Context

Multiple DEM products exist at varying resolutions. Users should not need to know which
DEM covers their area or manually select a product.

## Decision

Automatic resolution hierarchy: KyFromAbove 5ft → 3DEP 1m → 3DEP 1/3 arc-second.
The data-broker queries STAC catalogs and selects the highest-resolution product with
coverage for the AOI. No user override exposed in v1.

## Alternatives Considered

- **User-selectable DEM** — Rejected for v1. Adds UI complexity. May be added later
  as an advanced option.
- **Single product (3DEP 1/3 arc-second only)** — Rejected. Wastes available high-res
  data in areas with 1m or better coverage.

## Consequences

- Data-broker must query multiple STAC catalogs and merge coverage metadata.
- Delineation results may differ in quality across regions based on available resolution.
- Kentucky benefits from KyFromAbove's superior resolution.
