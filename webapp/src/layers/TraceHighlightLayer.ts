/**
 * TraceHighlightLayer — highlighted upstream/downstream trace results.
 *
 * Renders traced flowlines with a bright, distinctive color over the base flowline layer.
 */

import { GeoJsonLayer } from "@deck.gl/layers";
import type { FeatureCollection } from "geojson";

export function createTraceHighlightLayer(
  data: FeatureCollection | null,
  direction: "upstream" | "downstream",
  options?: { id?: string; visible?: boolean }
) {
  if (!data) return null;

  const color: [number, number, number, number] =
    direction === "upstream" ? [255, 200, 0, 230] : [255, 80, 200, 230];

  return new GeoJsonLayer({
    id: options?.id ?? `trace-${direction}-layer`,
    data,
    visible: options?.visible ?? true,
    pickable: true,
    stroked: true,
    filled: false,
    getLineColor: color,
    getLineWidth: 3,
    lineWidthMinPixels: 2,
  });
}
