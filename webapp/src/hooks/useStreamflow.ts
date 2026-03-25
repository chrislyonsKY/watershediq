/**
 * useStreamflow — fetches live USGS instantaneous values for the current map extent.
 *
 * Debounced to avoid hammering the API during rapid pan/zoom.
 * Re-fetches when the map viewport changes.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import type { GageObservation } from "@/lib/api";
import { getStreamflow } from "@/lib/api";
import { useMapContext } from "@/context/MapContext";

const DEBOUNCE_MS = 500;

export function useStreamflow() {
  const { map } = useMapContext();
  const [gages, setGages] = useState<GageObservation[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const fetchGages = useCallback(async () => {
    if (!map) return;
    const bounds = map.getBounds();
    const bbox = `${bounds.getWest()},${bounds.getSouth()},${bounds.getEast()},${bounds.getNorth()}`;

    setLoading(true);
    setError(null);
    try {
      const data = await getStreamflow(bbox);
      setGages(data.observations);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch streamflow");
    } finally {
      setLoading(false);
    }
  }, [map]);

  useEffect(() => {
    if (!map) return;

    const handler = () => {
      if (timerRef.current) clearTimeout(timerRef.current);
      timerRef.current = setTimeout(fetchGages, DEBOUNCE_MS);
    };

    map.on("moveend", handler);
    // Initial fetch
    handler();

    return () => {
      map.off("moveend", handler);
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, [map, fetchGages]);

  return { gages, loading, error, refetch: fetchGages };
}
