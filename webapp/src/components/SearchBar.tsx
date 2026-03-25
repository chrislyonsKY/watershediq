/**
 * SearchBar — HUC code / COMID search with validation feedback.
 */

import { useState, useCallback } from "react";
import { validateHuc, traceUpstream } from "@/lib/api";
import { useMapContext } from "@/context/MapContext";

export function SearchBar() {
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const { setActiveHuc, setSelectedComid, setTraceResult } = useMapContext();

  const handleSearch = useCallback(async () => {
    const trimmed = query.trim();
    if (!trimmed) return;

    setLoading(true);
    setFeedback(null);

    try {
      // Try as HUC code first
      if (/^\d+$/.test(trimmed) && [2, 4, 6, 8, 10, 12].includes(trimmed.length)) {
        const results = await validateHuc([trimmed]);
        const result = results[0];
        if (result.valid) {
          setFeedback(`Valid HUC-${result.level}: ${trimmed}`);
          if (trimmed.length === 8) {
            setActiveHuc(trimmed);
          }
          return;
        }
      }

      // Try as COMID
      const comid = parseInt(trimmed, 10);
      if (!isNaN(comid) && comid > 0) {
        setSelectedComid(comid);
        setFeedback(`Tracing upstream from COMID ${comid}...`);
        const trace = await traceUpstream(comid);
        setTraceResult(trace.flowlines);
        setFeedback(
          `Found ${trace.flowline_count} flowlines (${trace.total_length_km.toFixed(1)} km)`
        );
        return;
      }

      setFeedback("Enter a valid HUC code (2-12 digits) or COMID");
    } catch (err) {
      setFeedback(
        err instanceof Error ? err.message : "Search failed"
      );
    } finally {
      setLoading(false);
    }
  }, [query, setActiveHuc, setSelectedComid, setTraceResult]);

  return (
    <div className="control-section">
      <h3>Search</h3>
      <div className="search-bar">
        <input
          type="text"
          placeholder="HUC code or COMID..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && handleSearch()}
          disabled={loading}
        />
        <button onClick={handleSearch} disabled={loading}>
          {loading ? "..." : "Go"}
        </button>
      </div>
      {feedback && (
        <div className="info-card" style={{ marginTop: 8 }}>
          <span className="value" style={{ fontSize: 13 }}>
            {feedback}
          </span>
        </div>
      )}
    </div>
  );
}
