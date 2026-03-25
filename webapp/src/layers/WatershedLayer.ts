/**
 * WatershedLayer — basin boundary polygons with fill and outline.
 */

import { GeoJsonLayer } from "@deck.gl/layers";
import type { Feature, FeatureCollection } from "geojson";

export function createWatershedLayer(
  data: GeoJSON.Feature | GeoJSON.FeatureCollection | null,
  options?: { id?: string; visible?: boolean }
) {
  if (!data) return null;

  const fc: FeatureCollection =
    data.type === "FeatureCollection"
      ? data
      : { type: "FeatureCollection", features: [data as Feature] };

  return new GeoJsonLayer({
    id: options?.id ?? "watershed-layer",
    data: fc,
    visible: options?.visible ?? true,
    pickable: true,
    stroked: true,
    filled: true,
    getFillColor: [0, 150, 255, 30],
    getLineColor: [0, 212, 255, 200],
    getLineWidth: 2,
    lineWidthMinPixels: 2,
  });
}
