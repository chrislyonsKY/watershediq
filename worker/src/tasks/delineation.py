"""Watershed delineation tasks — CPU-bound DEM processing via Celery.

Uses pysheds as the default engine. WhiteboxTools available for advanced operations
(e.g., breach depressions, multi-direction flow). Tasks run in the compute-worker
container, isolated from the async API event loop.
"""

from __future__ import annotations

import tempfile
import time
from pathlib import Path

import numpy as np
import rasterio
import structlog
from celery import shared_task
from rasterio.merge import merge
from rasterio.transform import rowcol
from shapely.geometry import mapping, shape
from shapely.ops import unary_union

logger = structlog.get_logger()

# D8 direction map used by pysheds (N, NE, E, SE, S, SW, W, NW)
_D8_DIRMAP = (64, 128, 1, 2, 4, 8, 16, 32)

# Snap search radius in grid cells
_SNAP_RADIUS = 15

# Accumulation threshold for snapping (top 5% of flow)
_ACC_SNAP_THRESHOLD_QUANTILE = 0.95


@shared_task(bind=True, max_retries=2, default_retry_delay=30)
def delineate_watershed(
    self,
    pour_point_lon: float,
    pour_point_lat: float,
    dem_tile_hrefs: list[str],
    resolution_m: float,
    engine: str = "pysheds",
) -> dict:
    """Delineate a watershed from a pour point using cloud-optimized DEM tiles.

    Args:
        pour_point_lon: Longitude of the pour point (EPSG:4326).
        pour_point_lat: Latitude of the pour point (EPSG:4326).
        dem_tile_hrefs: List of COG DEM asset URLs from STAC.
        resolution_m: DEM resolution in meters.
        engine: Processing engine — 'pysheds' (default) or 'whiteboxtools'.

    Returns:
        dict with keys:
            - boundary_geojson: Watershed boundary as GeoJSON Feature
            - area_sq_km: Watershed area
            - pour_point_elevation_m: Elevation at pour point
            - processing_time_s: Wall clock time
    """
    logger.info(
        "delineation.start",
        lon=pour_point_lon,
        lat=pour_point_lat,
        tile_count=len(dem_tile_hrefs),
        resolution_m=resolution_m,
        engine=engine,
    )

    try:
        if engine == "pysheds":
            return _delineate_pysheds(
                pour_point_lon, pour_point_lat, dem_tile_hrefs, resolution_m
            )
        elif engine == "whiteboxtools":
            return _delineate_wbt(
                pour_point_lon, pour_point_lat, dem_tile_hrefs, resolution_m
            )
        else:
            raise ValueError(
                f"Unknown engine: {engine}. Use 'pysheds' or 'whiteboxtools'."
            )
    except Exception as exc:
        logger.error(
            "delineation.failed",
            lon=pour_point_lon,
            lat=pour_point_lat,
            engine=engine,
            error=str(exc),
        )
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=2, default_retry_delay=30)
def compute_flow_accumulation(
    self,
    dem_tile_hrefs: list[str],
    resolution_m: float,
) -> dict:
    """Compute flow accumulation grid for terrain visualization.

    Used by the 3D terrain view to render flow paths on the Babylon.js surface.

    Args:
        dem_tile_hrefs: List of COG DEM asset URLs from STAC.
        resolution_m: DEM resolution in meters.

    Returns:
        dict with keys:
            - accumulation: Flow accumulation as nested list (row-major)
            - transform: Affine transform as 6-element list [a, b, c, d, e, f]
            - crs: CRS string (e.g. 'EPSG:4326')
            - shape: [rows, cols]
            - nodata: NoData value used
            - processing_time_s: Wall clock time
    """
    from pysheds.grid import Grid

    t0 = time.perf_counter()

    logger.info(
        "flow_accumulation.start",
        tile_count=len(dem_tile_hrefs),
        resolution_m=resolution_m,
    )

    try:
        dem_array, transform, crs, nodata = _fetch_and_mosaic_tiles(dem_tile_hrefs)

        grid = Grid()
        grid.add_gridded_data(
            data=dem_array,
            data_name="dem",
            affine=transform,
            crs=crs,
            nodata=nodata,
        )

        logger.info("flow_accumulation.conditioning")
        pit_filled = grid.fill_pits("dem")
        grid.add_gridded_data(
            pit_filled, "pit_filled", affine=transform, crs=crs, nodata=nodata
        )

        inflated = grid.resolve_flats("pit_filled")
        grid.add_gridded_data(
            inflated, "inflated", affine=transform, crs=crs, nodata=nodata
        )

        logger.info("flow_accumulation.flowdir")
        fdir = grid.flowdir("inflated", dirmap=_D8_DIRMAP)
        grid.add_gridded_data(
            fdir, "fdir", affine=transform, crs=crs, nodata=0
        )

        logger.info("flow_accumulation.accumulation")
        acc = grid.accumulation("fdir", dirmap=_D8_DIRMAP)

        # Log-transform for visualization friendliness; replace nodata / zero
        acc_safe = np.where(acc > 0, acc, 1).astype(np.float64)
        acc_log = np.log1p(acc_safe)

        elapsed = time.perf_counter() - t0
        logger.info("flow_accumulation.complete", processing_time_s=round(elapsed, 2))

        return {
            "accumulation": acc_log.tolist(),
            "transform": list(transform)[:6],
            "crs": str(crs),
            "shape": list(acc_log.shape),
            "nodata": 0.0,
            "processing_time_s": round(elapsed, 3),
        }

    except Exception as exc:
        logger.error("flow_accumulation.failed", error=str(exc))
        raise self.retry(exc=exc)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _fetch_and_mosaic_tiles(
    tile_hrefs: list[str],
) -> tuple[np.ndarray, rasterio.Affine, rasterio.crs.CRS, float]:
    """Fetch COG DEM tiles via /vsicurl/ and mosaic into a single array.

    Returns:
        Tuple of (dem_array, affine_transform, crs, nodata_value).
    """
    if not tile_hrefs:
        raise ValueError("No DEM tile HREFs provided")

    datasets = []
    try:
        for href in tile_hrefs:
            # Prefix with /vsicurl/ for HTTP-based GDAL virtual filesystem
            vsi_path = f"/vsicurl/{href}" if not href.startswith("/vsi") else href
            logger.debug("tile.open", href=vsi_path)
            ds = rasterio.open(vsi_path)
            datasets.append(ds)

        if len(datasets) == 1:
            ds = datasets[0]
            dem_array = ds.read(1).astype(np.float64)
            transform = ds.transform
            crs = ds.crs
            nodata = ds.nodata if ds.nodata is not None else -9999.0
        else:
            mosaic, mosaic_transform = merge(datasets)
            dem_array = mosaic[0].astype(np.float64)
            transform = mosaic_transform
            crs = datasets[0].crs
            nodata = datasets[0].nodata if datasets[0].nodata is not None else -9999.0

        logger.info(
            "tiles.mosaic_complete",
            shape=dem_array.shape,
            tile_count=len(datasets),
        )
        return dem_array, transform, crs, nodata

    finally:
        for ds in datasets:
            ds.close()


def _polygonize_catchment(
    catch_view: np.ndarray,
    transform: rasterio.Affine,
    crs: rasterio.crs.CRS,
) -> dict:
    """Convert a binary catchment raster to a GeoJSON Feature.

    Args:
        catch_view: 2D boolean/uint8 array where 1 = inside catchment.
        transform: Affine transform of the raster.
        crs: CRS of the raster.

    Returns:
        GeoJSON Feature dict with Polygon/MultiPolygon geometry.
    """
    from rasterio.features import shapes as rio_shapes

    mask = catch_view.astype(np.uint8)
    polygons = []
    for geom, value in rio_shapes(mask, transform=transform):
        if value == 1:
            polygons.append(shape(geom))

    if not polygons:
        raise ValueError("Catchment delineation produced no polygons")

    boundary = unary_union(polygons)

    return {
        "type": "Feature",
        "geometry": mapping(boundary),
        "properties": {"crs": str(crs)},
    }


def _compute_area_sq_km(geojson_geometry: dict) -> float:
    """Compute geodesic area in square kilometres from a GeoJSON geometry.

    Uses a simple spherical approximation via Shapely buffered area
    projected to an equal-area CRS (EPSG:6933 — Cylindrical Equal Area).
    """
    import pyproj
    from shapely import ops

    geom = shape(geojson_geometry)
    project = pyproj.Transformer.from_crs(
        "EPSG:4326", "EPSG:6933", always_xy=True
    ).transform
    projected = ops.transform(project, geom)
    return round(projected.area / 1_000_000, 4)


# ---------------------------------------------------------------------------
# Pysheds engine
# ---------------------------------------------------------------------------


def _delineate_pysheds(
    lon: float, lat: float, tile_hrefs: list[str], resolution_m: float
) -> dict:
    """Delineate using pysheds (pure Python, default engine).

    Pipeline:
    1. Fetch COG DEM tiles via STAC asset HREFs
    2. Mosaic tiles covering the AOI
    3. Fill pits / resolve flats
    4. Compute flow direction (D8)
    5. Compute flow accumulation
    6. Snap pour point to highest accumulation cell within search radius
    7. Delineate catchment
    8. Polygonize and return as GeoJSON
    """
    from pysheds.grid import Grid

    t0 = time.perf_counter()

    # ── 1–2. Fetch and mosaic DEM tiles ──────────────────────────────────
    dem_array, transform, crs, nodata = _fetch_and_mosaic_tiles(tile_hrefs)

    grid = Grid()
    grid.add_gridded_data(
        data=dem_array,
        data_name="dem",
        affine=transform,
        crs=crs,
        nodata=nodata,
    )

    # ── 3. Fill pits and resolve flats ───────────────────────────────────
    logger.info("pysheds.fill_pits")
    pit_filled = grid.fill_pits("dem")
    grid.add_gridded_data(
        pit_filled, "pit_filled", affine=transform, crs=crs, nodata=nodata
    )

    logger.info("pysheds.resolve_flats")
    inflated = grid.resolve_flats("pit_filled")
    grid.add_gridded_data(
        inflated, "inflated", affine=transform, crs=crs, nodata=nodata
    )

    # ── 4. Compute flow direction (D8) ───────────────────────────────────
    logger.info("pysheds.flowdir")
    fdir = grid.flowdir("inflated", dirmap=_D8_DIRMAP)
    grid.add_gridded_data(fdir, "fdir", affine=transform, crs=crs, nodata=0)

    # ── 5. Compute flow accumulation ─────────────────────────────────────
    logger.info("pysheds.accumulation")
    acc = grid.accumulation("fdir", dirmap=_D8_DIRMAP)
    grid.add_gridded_data(acc, "acc", affine=transform, crs=crs, nodata=0)

    # ── 6. Snap pour point to high-accumulation cell ─────────────────────
    acc_threshold = np.nanquantile(acc[acc > 0], _ACC_SNAP_THRESHOLD_QUANTILE)
    snap_mask = acc > acc_threshold

    logger.info(
        "pysheds.snap_pour_point",
        lon=lon,
        lat=lat,
        acc_threshold=float(acc_threshold),
    )
    snapped_xy = grid.snap_to_mask(snap_mask, (lon, lat), return_dist=False)
    snap_lon, snap_lat = float(snapped_xy[0]), float(snapped_xy[1])
    logger.info("pysheds.snapped", snap_lon=snap_lon, snap_lat=snap_lat)

    # Extract elevation at snapped pour point
    row, col = rowcol(transform, snap_lon, snap_lat)
    pour_point_elev = float(dem_array[row, col])

    # ── 7. Delineate catchment ───────────────────────────────────────────
    logger.info("pysheds.catchment")
    catch = grid.catchment(
        x=snap_lon,
        y=snap_lat,
        fdir="fdir",
        dirmap=_D8_DIRMAP,
        xytype="coordinate",
    )

    # Create boolean view of the catchment
    catch_array = np.asarray(catch, dtype=np.uint8)
    catch_array = np.where(catch_array > 0, 1, 0).astype(np.uint8)

    # ── 8. Polygonize and build result ───────────────────────────────────
    logger.info("pysheds.polygonize")
    boundary_feature = _polygonize_catchment(catch_array, transform, crs)

    area_sq_km = _compute_area_sq_km(boundary_feature["geometry"])

    elapsed = time.perf_counter() - t0
    logger.info(
        "pysheds.complete",
        area_sq_km=area_sq_km,
        processing_time_s=round(elapsed, 2),
    )

    return {
        "boundary_geojson": boundary_feature,
        "area_sq_km": area_sq_km,
        "pour_point_snapped": {"lon": snap_lon, "lat": snap_lat},
        "pour_point_elevation_m": pour_point_elev,
        "resolution_m": resolution_m,
        "engine": "pysheds",
        "processing_time_s": round(elapsed, 3),
    }


# ---------------------------------------------------------------------------
# WhiteboxTools engine
# ---------------------------------------------------------------------------


def _delineate_wbt(
    lon: float, lat: float, tile_hrefs: list[str], resolution_m: float
) -> dict:
    """Delineate using WhiteboxTools (Rust binary, advanced operations).

    Used for:
    - Breach depressions (more robust than pit filling for flat terrain)
    - Multi-direction flow (D-infinity)
    - Large AOIs where pysheds memory usage is prohibitive

    Pipeline:
    1. Fetch and mosaic COG DEM tiles
    2. Write mosaic to temp GeoTIFF (WBT operates on files)
    3. Breach depressions (least-cost path)
    4. Compute D-infinity flow accumulation
    5. Snap pour point
    6. Delineate watershed
    7. Polygonize and return as GeoJSON
    """
    from whitebox import WhiteboxTools

    t0 = time.perf_counter()

    # ── 1. Fetch and mosaic ──────────────────────────────────────────────
    dem_array, transform, crs, nodata = _fetch_and_mosaic_tiles(tile_hrefs)

    with tempfile.TemporaryDirectory(prefix="wbt_") as tmpdir:
        tmp = Path(tmpdir)
        dem_path = str(tmp / "dem.tif")
        breached_path = str(tmp / "breached.tif")
        fdir_path = str(tmp / "fdir.tif")
        acc_path = str(tmp / "acc.tif")
        pour_path = str(tmp / "pour.tif")
        catch_path = str(tmp / "catchment.tif")

        # ── 2. Write mosaic to temp GeoTIFF ──────────────────────────────
        _write_geotiff(dem_path, dem_array, transform, crs, nodata)

        wbt = WhiteboxTools()
        wbt.set_verbose_mode(False)
        wbt.set_working_dir(str(tmp))

        # ── 3. Breach depressions ────────────────────────────────────────
        logger.info("wbt.breach_depressions")
        ret = wbt.breach_depressions_least_cost(
            dem_path, breached_path, dist=10, fill=True
        )
        if ret != 0:
            raise RuntimeError(
                f"WhiteboxTools breach_depressions_least_cost failed (exit {ret})"
            )

        # ── 4. D-infinity flow accumulation ──────────────────────────────
        logger.info("wbt.d_inf_flow_accumulation")
        # First compute D8 flow pointer for watershed extraction
        ret = wbt.d8_pointer(breached_path, fdir_path)
        if ret != 0:
            raise RuntimeError(f"WhiteboxTools d8_pointer failed (exit {ret})")

        ret = wbt.d_inf_flow_accumulation(breached_path, acc_path)
        if ret != 0:
            raise RuntimeError(
                f"WhiteboxTools d_inf_flow_accumulation failed (exit {ret})"
            )

        # ── 5. Snap pour point ───────────────────────────────────────────
        logger.info("wbt.snap_pour_point", lon=lon, lat=lat)

        # Read accumulation raster to find snap location
        with rasterio.open(acc_path) as acc_ds:
            acc_data = acc_ds.read(1)
            acc_transform = acc_ds.transform

        row, col = rowcol(acc_transform, lon, lat)
        rows, cols = acc_data.shape

        # Search window around pour point
        r_min = max(0, row - _SNAP_RADIUS)
        r_max = min(rows, row + _SNAP_RADIUS + 1)
        c_min = max(0, col - _SNAP_RADIUS)
        c_max = min(cols, col + _SNAP_RADIUS + 1)

        window = acc_data[r_min:r_max, c_min:c_max]
        local_idx = np.unravel_index(np.argmax(window), window.shape)
        snap_row = r_min + local_idx[0]
        snap_col = c_min + local_idx[1]

        snap_lon = float(acc_transform.c + (snap_col + 0.5) * acc_transform.a)
        snap_lat = float(acc_transform.f + (snap_row + 0.5) * acc_transform.e)

        logger.info("wbt.snapped", snap_lon=snap_lon, snap_lat=snap_lat)

        # Read elevation at snapped pour point
        with rasterio.open(dem_path) as dem_ds:
            elev_row, elev_col = rowcol(dem_ds.transform, snap_lon, snap_lat)
            pour_point_elev = float(dem_ds.read(1)[elev_row, elev_col])

        # Create pour point raster (single cell = 1)
        pour_array = np.zeros_like(acc_data, dtype=np.uint8)
        pour_array[snap_row, snap_col] = 1
        _write_geotiff(
            pour_path, pour_array, acc_transform, crs, nodata=0
        )

        # ── 6. Delineate watershed ───────────────────────────────────────
        logger.info("wbt.watershed")
        ret = wbt.watershed(fdir_path, pour_path, catch_path)
        if ret != 0:
            raise RuntimeError(f"WhiteboxTools watershed failed (exit {ret})")

        # ── 7. Polygonize ────────────────────────────────────────────────
        logger.info("wbt.polygonize")
        with rasterio.open(catch_path) as catch_ds:
            catch_data = catch_ds.read(1)
            catch_transform = catch_ds.transform
            catch_crs = catch_ds.crs

        # WBT watershed output: catchment cells share a common ID
        catch_binary = np.where(
            (catch_data > 0) & (catch_data != nodata), 1, 0
        ).astype(np.uint8)

        boundary_feature = _polygonize_catchment(
            catch_binary, catch_transform, catch_crs
        )

    area_sq_km = _compute_area_sq_km(boundary_feature["geometry"])

    elapsed = time.perf_counter() - t0
    logger.info(
        "wbt.complete",
        area_sq_km=area_sq_km,
        processing_time_s=round(elapsed, 2),
    )

    return {
        "boundary_geojson": boundary_feature,
        "area_sq_km": area_sq_km,
        "pour_point_snapped": {"lon": snap_lon, "lat": snap_lat},
        "pour_point_elevation_m": pour_point_elev,
        "resolution_m": resolution_m,
        "engine": "whiteboxtools",
        "processing_time_s": round(elapsed, 3),
    }


def _write_geotiff(
    path: str,
    array: np.ndarray,
    transform: rasterio.Affine,
    crs: rasterio.crs.CRS,
    nodata: float,
) -> None:
    """Write a 2D numpy array to a single-band GeoTIFF."""
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=array.shape[0],
        width=array.shape[1],
        count=1,
        dtype=array.dtype,
        crs=crs,
        transform=transform,
        nodata=nodata,
    ) as dst:
        dst.write(array, 1)
