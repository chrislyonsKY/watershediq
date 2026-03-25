/**
 * FlowlineLayer — NHDPlus flowlines color-coded by stream order.
 *
 * Renders flowlines as a GeoJsonLayer with Strahler stream order mapped to color and width.
 */

import { GeoJsonLayer } from "@deck.gl/layers";
import type { FeatureCollection } from "geojson";

const ORDER_COLORS: Record<number, [number, number, number, number]> = {
  1: [80, 120, 200, 120],
  2: [60, 130, 210, 150],
  3: [40, 150, 220, 180],
  4: [20, 170, 240, 210],
  5: [0, 190, 255, 230],
  6: [0, 212, 255, 255],
  7: [0, 230, 255, 255],
};

const ORDER_WIDTHS: Record<number, number> = {
  1: 1,
  2: 1.5,
  3: 2,
  4: 3,
  5: 4,
  6: 5,
  7: 6,
};

export function createFlowlineLayer(
  data: FeatureCollection | null,
  options?: { id?: string; visible?: boolean; highlightComid?: number | null }
) {
  if (!data) return null;

  return new GeoJsonLayer({
    id: options?.id ?? "flowline-layer",
    data,
    visible: options?.visible ?? true,
    pickable: true,
    stroked: true,
    filled: false,
    lineWidthMinPixels: 1,
    getLineColor: (f) => {
      const order = (f.properties?.stream_order as number) ?? 1;
      const comid = f.properties?.comid as number;
      if (options?.highlightComid && comid === options.highlightComid) {
        return [255, 200, 0, 255] as [number, number, number, number];
      }
      return ORDER_COLORS[Math.min(order, 7)] ?? ORDER_COLORS[1];
    },
    getLineWidth: (f) => {
      const order = (f.properties?.stream_order as number) ?? 1;
      return ORDER_WIDTHS[Math.min(order, 7)] ?? 1;
    },
    lineWidthScale: 1,
    updateTriggers: {
      getLineColor: [options?.highlightComid],
    },
  });
}
