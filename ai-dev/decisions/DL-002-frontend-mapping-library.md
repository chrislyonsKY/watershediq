# DL-002: deck.gl + MapLibre for Frontend Mapping

**Date:** 2026-03-25
**Status:** Accepted
**Author:** Chris Lyons

## Context

WatershedIQ is GPL-3.0 open source with audience "anyone." The frontend mapping library
must be fully open with no API key friction.

## Decision

Use deck.gl + MapLibre GL JS for the 2D analytical map. Babylon.js for the 3D terrain
panel (collapsible, side-by-side layout).

## Alternatives Considered

- **ArcGIS JS SDK 5.0** — Rejected. Esri licensing adds friction for open-source community
  users. Strong candidate for a future internal (EEC) variant.
- **MapLibre only** — Rejected. deck.gl's WebGL layer system is essential for custom
  particle flow animation. MapLibre alone lacks the rendering flexibility.
- **deck.gl + Mapbox** — Rejected. Mapbox GL JS v2+ requires an API key.

## Consequences

- No Esri dependency in the open-source build.
- Custom deck.gl layers required for flow particle animation (TripsLayer adaptation).
- Two WebGL contexts (deck.gl + Babylon.js) require careful GPU budget management.
