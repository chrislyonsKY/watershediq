# Data Handling Guardrails

## Credentials & API Keys

- NEVER hardcode API keys, passwords, or connection strings in source code
- Connection strings sourced from environment variables only (see `db/config.py`)
- BYOK LLM API keys exist in browser session only — never logged, never persisted server-side
- Redis and PostGIS credentials set via docker-compose environment block
- `.env` files are gitignored — use `.env.example` as a template

## External API Usage

- All external API calls go through the data-broker module — no direct calls from other modules
- All external calls include explicit timeouts (default 30s, configurable)
- All external calls implement retry with exponential backoff on 429/5xx
- Circuit breaker pattern: if an upstream API fails 5 consecutive times, serve stale cache
  with a warning header for the configured cache TTL, then retry
- Rate limit compliance: respect USGS guidance (~100 req/min), use Redis cache to minimize calls
- User-Agent header on all external requests: `WatershedIQ/0.1.0 (https://github.com/chrislyonsKY/watershediq)`

## Caching Rules

| Source | Cache Location | TTL | Key Pattern |
|--------|---------------|-----|-------------|
| USGS Instantaneous Values | Redis | 5 min | `usgs:iv:{site_no}` |
| NLDI Flowlines | PostGIS | 7 days | HUC8 code in `flowlines.huc8` |
| WBD Boundaries | PostGIS | 30 days | HUC code in `watershed_boundaries.huc_code` |
| STAC Tile Index | PostGIS | 24 hours | `dem_tile_index.tile_id` |
| EPA STORET | Redis | 1 hour | `storet:{location_id}:{characteristic}` |

- Cache invalidation is TTL-based only — no manual purge endpoints in v1
- Stale cache served with `X-WatershedIQ-Cache: stale` header when upstream is unavailable

## Spatial Data

- All geometries stored and transmitted in EPSG:4326 (WGS 84) unless explicitly documented
- All area calculations use geodesic methods (not planar) — `shapely` with `pyproj` transformer
- GeoJSON is the primary interchange format for API responses
- GeoParquet is the bulk export format (post-v1 feature)
- NHDPlus COMIDs are integers — never store as strings

## Logging

- Structured logging via `structlog` — JSON format in production
- Log levels: DEBUG for cache hits/misses, INFO for API requests, WARNING for stale cache,
  ERROR for failed external calls
- Never log API keys, credentials, or full request bodies containing user data
- Log COMID, HUC codes, and bounding boxes for request tracing — these are not PII

## Output Files

- No internal server paths, connection strings, or infrastructure details in API responses
- Error responses use standard HTTP status codes with descriptive messages — no stack traces
  in production (FastAPI debug=False)
