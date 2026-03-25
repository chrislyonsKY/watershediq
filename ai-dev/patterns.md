# WatershedIQ — Code Patterns

## Cache-or-Fetch (data-broker pattern)

Every external data access follows the same pattern: check PostGIS/Redis cache first,
fetch from external API on miss, persist to cache, return.

```python
async def get_or_fetch(
    cache_key: str,
    fetch_fn: Callable,
    cache_ttl: int,
    db: AsyncSession,
) -> T:
    """Generic cache-or-fetch with PostGIS persistence and Redis TTL."""
    # 1. Check Redis (fast, short-lived)
    cached = await redis.get(cache_key)
    if cached:
        return deserialize(cached)

    # 2. Check PostGIS (persistent, long-lived)
    db_result = await db.query(...).filter_by(cache_key=cache_key).first()
    if db_result and not db_result.is_stale():
        await redis.setex(cache_key, cache_ttl, serialize(db_result))
        return db_result

    # 3. Fetch from external API
    fresh = await fetch_fn()

    # 4. Persist to both layers
    await db.merge(fresh)
    await db.commit()
    await redis.setex(cache_key, cache_ttl, serialize(fresh))

    return fresh
```

### Anti-pattern: Direct external API calls
```python
# ❌ WRONG — no caching, no retry, blocks on external API
async def get_flowlines(huc8: str):
    resp = await httpx.get(f"https://labs.waterdata.usgs.gov/api/nldi/...")
    return resp.json()

# ✅ CORRECT — cache-or-fetch with fallback
async def get_flowlines(huc8: str, db: AsyncSession):
    return await get_or_fetch(
        cache_key=f"flowlines:huc8:{huc8}",
        fetch_fn=lambda: nldi_client.get_flowlines(huc8),
        cache_ttl=settings.nldi_cache_ttl,
        db=db,
    )
```

---

## Celery Task Submission (compute-worker pattern)

Long-running DEM operations go through Celery. The API returns a task ID immediately;
the frontend polls for status.

```python
# In the API router
@router.post("/compute/delineate")
async def delineate(request: DelineateRequest) -> dict:
    task = delineate_watershed.delay(
        pour_point_lon=request.longitude,
        pour_point_lat=request.latitude,
        dem_tile_hrefs=request.tile_hrefs,
        resolution_m=request.resolution_m,
    )
    return {"task_id": task.id, "status": "queued"}

@router.get("/compute/status/{task_id}")
async def task_status(task_id: str) -> dict:
    result = AsyncResult(task_id)
    if result.ready():
        return {"status": "complete", "result": result.get()}
    return {"status": result.state}
```

### Anti-pattern: In-process DEM computation
```python
# ❌ WRONG — blocks async event loop, entire API unresponsive during delineation
@router.post("/compute/delineate")
async def delineate(request: DelineateRequest):
    result = run_pysheds_delineation(request)  # 30-second blocking call
    return result
```

---

## Extent-Scoped Data Fetching (frontend pattern)

The frontend sends viewport bounds to the API when the map moves. Debounced to avoid
hammering the API during rapid pan/zoom.

```typescript
// In a React hook
function useExtentData(map: maplibregl.Map) {
  const [gages, setGages] = useState<GageObservation[]>([]);

  useEffect(() => {
    const handler = debounce(async () => {
      const bounds = map.getBounds();
      const bbox = `${bounds.getWest()},${bounds.getSouth()},${bounds.getEast()},${bounds.getNorth()}`;
      const data = await getStreamflow(bbox);
      setGages(data.observations);
    }, 500); // 500ms debounce

    map.on("moveend", handler);
    return () => map.off("moveend", handler);
  }, [map]);

  return gages;
}
```

---

## Module Service Layer (internal API boundary)

Each API module has a service layer between the router and the database. Routers handle
HTTP concerns (request parsing, response formatting). Services handle business logic.

```python
# router.py — HTTP layer
@router.post("/trace/upstream", response_model=TraceResponse)
async def trace_upstream(
    request: TraceRequest,
    db: AsyncSession = Depends(get_session),
) -> TraceResponse:
    flowlines = await hydro_service.trace_upstream(db, request.comid, request.max_distance_km)
    return TraceResponse(
        origin_comid=request.comid,
        direction="upstream",
        flowline_count=len(flowlines),
        total_length_km=sum(f.lengthkm for f in flowlines),
        flowlines=to_feature_collection(flowlines),
    )

# service.py — business logic
async def trace_upstream(
    db: AsyncSession,
    comid: int,
    max_distance_km: float | None = None,
) -> list[Flowline]:
    # Ensure HUC8 is cached
    huc8 = await get_huc8_for_comid(db, comid)
    await ensure_huc8_cached(db, huc8)
    # Run recursive CTE
    return await execute_upstream_trace(db, comid, max_distance_km)
```

### Anti-pattern: Business logic in routers
```python
# ❌ WRONG — router does too much
@router.post("/trace/upstream")
async def trace_upstream(request: TraceRequest, db = Depends(get_session)):
    result = await db.execute(text("WITH RECURSIVE upstream AS ..."))
    flowlines = result.fetchall()
    # 50 lines of data transformation here...
    return {...}
```
