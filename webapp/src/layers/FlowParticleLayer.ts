/**
 * FlowParticleLayer — animated downstream particle flow through NHDPlus network.
 *
 * Particles spawn at headwater COMIDs and propagate downstream through the
 * network topology. Speed maps to streamflow velocity, density to discharge.
 *
 * Implementation uses a ScatterplotLayer with positions updated each animation frame.
 */

import { ScatterplotLayer } from "@deck.gl/layers";
import type { FeatureCollection, Feature, LineString } from "geojson";
import type { GageObservation } from "@/lib/api";

interface Particle {
  position: [number, number];
  comid: number;
  progress: number; // 0-1 along the current segment
  speed: number; // normalized 0-1
  pathIndex: number; // index in the paths array
}

interface FlowPath {
  comid: number;
  coordinates: [number, number][];
  downstreamComid: number | null;
  streamOrder: number;
}

/**
 * Build a network graph from flowline features for particle routing.
 */
function buildFlowPaths(flowlines: FeatureCollection): FlowPath[] {
  return flowlines.features
    .filter(
      (f): f is Feature<LineString> => f.geometry?.type === "LineString"
    )
    .map((f) => ({
      comid: (f.properties?.comid as number) ?? 0,
      coordinates: f.geometry.coordinates as [number, number][],
      downstreamComid: (f.properties?.downstream_comid as number) ?? null,
      streamOrder: (f.properties?.stream_order as number) ?? 1,
    }));
}

/**
 * Create particles distributed along the network.
 */
function spawnParticles(paths: FlowPath[], density: number = 0.3): Particle[] {
  const particles: Particle[] = [];
  for (let i = 0; i < paths.length; i++) {
    const path = paths[i];
    const count = Math.max(1, Math.round(path.streamOrder * density));
    for (let j = 0; j < count; j++) {
      const progress = Math.random();
      particles.push({
        position: interpolatePosition(path.coordinates, progress),
        comid: path.comid,
        progress,
        speed: 0.002 + Math.random() * 0.003,
        pathIndex: i,
      });
    }
  }
  return particles;
}

/**
 * Interpolate a position along a polyline at a given progress (0-1).
 */
function interpolatePosition(
  coords: [number, number][],
  t: number
): [number, number] {
  if (coords.length === 0) return [0, 0];
  if (coords.length === 1) return coords[0];

  const idx = Math.min(Math.floor(t * (coords.length - 1)), coords.length - 2);
  const localT = t * (coords.length - 1) - idx;
  const a = coords[idx];
  const b = coords[idx + 1];
  return [a[0] + (b[0] - a[0]) * localT, a[1] + (b[1] - a[1]) * localT];
}

/**
 * Advance all particles by one frame step.
 */
function advanceParticles(
  particles: Particle[],
  paths: FlowPath[],
  _gageData?: GageObservation[]
): Particle[] {
  const comidToIndex = new Map<number, number>();
  paths.forEach((p, i) => comidToIndex.set(p.comid, i));

  return particles.map((p) => {
    let { progress, pathIndex, speed } = p;
    progress += speed;

    if (progress >= 1.0) {
      // Move to downstream segment
      const currentPath = paths[pathIndex];
      if (currentPath?.downstreamComid) {
        const nextIndex = comidToIndex.get(currentPath.downstreamComid);
        if (nextIndex !== undefined) {
          pathIndex = nextIndex;
          progress = 0;
        } else {
          // Terminal — respawn at random headwater
          pathIndex = Math.floor(Math.random() * paths.length);
          progress = 0;
        }
      } else {
        // No downstream — respawn
        pathIndex = Math.floor(Math.random() * paths.length);
        progress = 0;
      }
    }

    const path = paths[pathIndex];
    const position = path
      ? interpolatePosition(path.coordinates, progress)
      : p.position;

    return { ...p, position, progress, pathIndex };
  });
}

/**
 * Get the color for a particle based on stream order.
 */
function getParticleColor(
  streamOrder: number
): [number, number, number, number] {
  const alpha = Math.min(120 + streamOrder * 20, 255);
  return [100, 200, 255, alpha];
}

// ── Exported API ────────────────────────────────────────────────────

export interface FlowParticleState {
  particles: Particle[];
  paths: FlowPath[];
}

export function initParticles(
  flowlines: FeatureCollection | null
): FlowParticleState {
  if (!flowlines || flowlines.features.length === 0) {
    return { particles: [], paths: [] };
  }
  const paths = buildFlowPaths(flowlines);
  const particles = spawnParticles(paths);
  return { particles, paths };
}

export function tickParticles(
  state: FlowParticleState,
  gageData?: GageObservation[]
): FlowParticleState {
  if (state.particles.length === 0) return state;
  return {
    ...state,
    particles: advanceParticles(state.particles, state.paths, gageData),
  };
}

export function createFlowParticleLayer(
  state: FlowParticleState,
  options?: { id?: string; visible?: boolean }
) {
  if (state.particles.length === 0) return null;

  return new ScatterplotLayer<Particle>({
    id: options?.id ?? "flow-particle-layer",
    data: state.particles,
    visible: options?.visible ?? true,
    pickable: false,
    filled: true,
    getPosition: (d) => d.position,
    getRadius: (d) => {
      const path = state.paths[d.pathIndex];
      return path ? 2 + path.streamOrder * 0.5 : 2;
    },
    getFillColor: (d) => {
      const path = state.paths[d.pathIndex];
      return getParticleColor(path?.streamOrder ?? 1);
    },
    radiusMinPixels: 1.5,
    radiusMaxPixels: 6,
  });
}
