/**
 * PourPointLayer — snapped pour points rendered as pulsing circles.
 */

import { ScatterplotLayer } from "@deck.gl/layers";

interface PourPoint {
  position: [number, number];
  comid: number;
}

export function createPourPointLayer(
  points: PourPoint[],
  options?: { id?: string; visible?: boolean }
) {
  return new ScatterplotLayer<PourPoint>({
    id: options?.id ?? "pour-point-layer",
    data: points,
    visible: options?.visible ?? true,
    pickable: true,
    filled: true,
    stroked: true,
    getPosition: (d) => d.position,
    getRadius: 8,
    getFillColor: [255, 100, 50, 220],
    getLineColor: [255, 255, 255, 255],
    getLineWidth: 2,
    radiusMinPixels: 6,
    radiusMaxPixels: 16,
  });
}

export type { PourPoint };
