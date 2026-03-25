/**
 * ControlPanel — left sidebar overlay with search, layer controls, and active data info.
 */

import { useMapContext } from "@/context/MapContext";
import { useStreamflow } from "@/hooks/useStreamflow";
import { SearchBar } from "./SearchBar";

export function ControlPanel() {
  const { activeHuc, selectedComid, traceResult } = useMapContext();
  const { gages, loading: gagesLoading } = useStreamflow();

  return (
    <div className="control-panel">
      <SearchBar />

      {activeHuc && (
        <div className="control-section">
          <h3>Active Watershed</h3>
          <div className="info-card">
            <div className="label">HUC-{activeHuc.length}</div>
            <div className="value">{activeHuc}</div>
          </div>
        </div>
      )}

      {selectedComid && (
        <div className="control-section">
          <h3>Selected Flowline</h3>
          <div className="info-card">
            <div className="label">COMID</div>
            <div className="value">{selectedComid}</div>
          </div>
          {traceResult && (
            <div className="info-card">
              <div className="label">Upstream Trace</div>
              <div className="value">
                {traceResult.features.length}
                <span className="unit">flowlines</span>
              </div>
            </div>
          )}
        </div>
      )}

      <div className="control-section">
        <h3>Live Gages</h3>
        {gagesLoading ? (
          <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
            Loading...
          </div>
        ) : (
          <>
            <div className="info-card">
              <div className="label">In View</div>
              <div className="value">
                {gages.length}
                <span className="unit">stations</span>
              </div>
            </div>
            {gages.slice(0, 3).map((g) => (
              <div className="info-card" key={g.site_no}>
                <div className="label">{g.site_name || g.site_no}</div>
                <div className="value">
                  {g.discharge_cfs != null
                    ? `${Math.round(g.discharge_cfs)}`
                    : "—"}
                  <span className="unit">cfs</span>
                </div>
              </div>
            ))}
          </>
        )}
      </div>
    </div>
  );
}
