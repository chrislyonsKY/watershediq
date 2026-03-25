/**
 * useFlowlines — fetches NHDPlus flowlines for a HUC8 from the data-broker.
 *
 * Triggers on activeHuc change. Returns GeoJSON FeatureCollection for deck.gl layers.
 */

import { useEffect, useState } from "react";
import { getFlowlines } from "@/lib/api";
import { useMapContext } from "@/context/MapContext";

export function useFlowlines() {
  const { activeHuc } = useMapContext();
  const [flowlines, setFlowlines] = useState<GeoJSON.FeatureCollection | null>(
    null
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!activeHuc || activeHuc.length !== 8) {
      setFlowlines(null);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);

    getFlowlines(activeHuc)
      .then((data) => {
        if (!cancelled) setFlowlines(data);
      })
      .catch((err) => {
        if (!cancelled)
          setError(
            err instanceof Error ? err.message : "Failed to fetch flowlines"
          );
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [activeHuc]);

  return { flowlines, loading, error };
}
