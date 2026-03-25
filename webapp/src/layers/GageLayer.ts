/**
 * GageLayer — USGS gage locations with live discharge values.
 *
 * Renders gages as circles sized by discharge with text labels.
 * Color encodes flood stage.
 */

import { ScatterplotLayer, TextLayer } from "@deck.gl/layers";
import type { GageObservation } from "@/lib/api";

const FLOOD_COLORS: Record<string, [number, number, number]> = {
  normal: [68, 255, 136],
  action: [255, 200, 0],
  minor: [255, 140, 0],
  moderate: [255, 68, 68],
  major: [200, 0, 0],
};

interface GagePoint {
  position: [number, number];
  observation: GageObservation;
}

export function createGageScatterLayer(
  gagePoints: GagePoint[],
  options?: { id?: string; visible?: boolean }
) {
  return new ScatterplotLayer<GagePoint>({
    id: options?.id ?? "gage-scatter-layer",
    data: gagePoints,
    visible: options?.visible ?? true,
    pickable: true,
    opacity: 0.85,
    filled: true,
    stroked: true,
    getPosition: (d) => d.position,
    getRadius: (d) => {
      const q = d.observation.discharge_cfs;
      if (!q) return 6;
      return Math.max(6, Math.min(30, Math.log10(q + 1) * 8));
    },
    getFillColor: (d) => {
      const stage = d.observation.flood_stage ?? "normal";
      return [...(FLOOD_COLORS[stage] ?? FLOOD_COLORS.normal), 200] as [
        number,
        number,
        number,
        number,
      ];
    },
    getLineColor: [255, 255, 255, 180],
    getLineWidth: 1,
    radiusMinPixels: 4,
    radiusMaxPixels: 30,
  });
}

export function createGageTextLayer(
  gagePoints: GagePoint[],
  options?: { id?: string; visible?: boolean }
) {
  return new TextLayer<GagePoint>({
    id: options?.id ?? "gage-text-layer",
    data: gagePoints,
    visible: options?.visible ?? true,
    pickable: false,
    getPosition: (d) => d.position,
    getText: (d) => {
      const q = d.observation.discharge_cfs;
      return q != null ? `${Math.round(q)} cfs` : "";
    },
    getSize: 11,
    getColor: [224, 224, 224, 255],
    getTextAnchor: "start" as const,
    getAlignmentBaseline: "center" as const,
    getPixelOffset: [12, 0],
    fontFamily: "Inter, system-ui, sans-serif",
    fontWeight: 600,
  });
}

export type { GagePoint };
