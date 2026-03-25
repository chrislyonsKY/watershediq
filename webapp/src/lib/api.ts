/**
 * WatershedIQ API client — typed interface to the backend.
 *
 * All API calls route through this module. No raw fetch() elsewhere in the app.
 */

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const AI_API_URL = import.meta.env.VITE_AI_API_URL ?? "http://localhost:8001";

// ── Types ─────────────────────────────────────────────────────────

export interface HucValidationResult {
  huc: string;
  valid: boolean;
  level: number | null;
  error: string | null;
}

export interface TraceResponse {
  origin_comid: number;
  direction: "upstream" | "downstream";
  flowline_count: number;
  total_length_km: number;
  flowlines: GeoJSON.FeatureCollection;
}

export interface SnapResponse {
  snapped_point: GeoJSON.Feature;
  comid: number;
  distance_m: number;
  stream_name: string | null;
}

export interface GageObservation {
  site_no: string;
  site_name: string;
  discharge_cfs: number | null;
  gage_height_ft: number | null;
  water_temp_c: number | null;
  observation_time: string;
  flood_stage: string | null;
}

export interface StreamflowResponse {
  gage_count: number;
  observations: GageObservation[];
  cached: boolean;
  cache_age_seconds: number | null;
}

// ── Hydro Engine ──────────────────────────────────────────────────

export async function validateHuc(hucCodes: string[]): Promise<HucValidationResult[]> {
  const res = await fetch(`${API_URL}/hydro/huc/validate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ huc_codes: hucCodes }),
  });
  if (!res.ok) throw new Error(`HUC validation failed: ${res.status}`);
  const data = await res.json();
  return data.results;
}

export async function traceUpstream(comid: number, maxDistanceKm?: number): Promise<TraceResponse> {
  const res = await fetch(`${API_URL}/hydro/trace/upstream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ comid, max_distance_km: maxDistanceKm }),
  });
  if (!res.ok) throw new Error(`Upstream trace failed: ${res.status}`);
  return res.json();
}

export async function traceDownstream(comid: number): Promise<TraceResponse> {
  const res = await fetch(`${API_URL}/hydro/trace/downstream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ comid }),
  });
  if (!res.ok) throw new Error(`Downstream trace failed: ${res.status}`);
  return res.json();
}

export async function snapPourPoint(
  lon: number,
  lat: number,
  searchRadiusM: number = 500
): Promise<SnapResponse> {
  const point: GeoJSON.Feature = {
    type: "Feature",
    geometry: { type: "Point", coordinates: [lon, lat] },
    properties: {},
  };
  const res = await fetch(`${API_URL}/hydro/snap`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ point, search_radius_m: searchRadiusM }),
  });
  if (!res.ok) throw new Error(`Pour point snap failed: ${res.status}`);
  return res.json();
}

// ── Data Broker ───────────────────────────────────────────────────

export async function getStreamflow(bbox: string): Promise<StreamflowResponse> {
  const res = await fetch(`${API_URL}/data/usgs/iv?bbox=${encodeURIComponent(bbox)}`);
  if (!res.ok) throw new Error(`Streamflow fetch failed: ${res.status}`);
  return res.json();
}

export async function getFlowlines(huc8: string): Promise<GeoJSON.FeatureCollection> {
  const res = await fetch(`${API_URL}/data/nldi/flowlines?huc8=${huc8}`);
  if (!res.ok) throw new Error(`Flowline fetch failed: ${res.status}`);
  return res.json();
}

// ── AI Engine ─────────────────────────────────────────────────────

export async function queryAI(
  query: string,
  apiKey: string,
  provider: string = "anthropic",
  mapContext?: Record<string, unknown>
): Promise<{ answer: string; map_actions: Record<string, unknown>[]; sources: string[] }> {
  const res = await fetch(`${AI_API_URL}/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, api_key: apiKey, provider, map_context: mapContext }),
  });
  if (!res.ok) throw new Error(`AI query failed: ${res.status}`);
  return res.json();
}
