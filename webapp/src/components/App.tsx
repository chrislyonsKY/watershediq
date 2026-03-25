/**
 * App — root component. Split-pane workbench layout.
 *
 * Left panel: 2D analysis map (deck.gl + MapLibre)
 * Right panel: 3D terrain view (Babylon.js, collapsible)
 */

import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import { MapProvider } from "@/context/MapContext";
import { MapView } from "./MapView";
import { TerrainPanel } from "./TerrainPanel";
import { ControlPanel } from "./ControlPanel";
import { AIChat } from "./AIChat";

export function App() {
  return (
    <MapProvider>
      <div className="app-layout">
        <header className="app-header">
          <h1>WatershedIQ</h1>
          <div className="status-bar">
            <div className="status-indicator">
              <span className="status-dot" />
              <span>API Connected</span>
            </div>
          </div>
        </header>

        <div className="app-body">
          <PanelGroup direction="horizontal">
            <Panel defaultSize={75} minSize={40}>
              <div style={{ position: "relative", width: "100%", height: "100%" }}>
                <MapView />
                <ControlPanel />
                <AIChat />
              </div>
            </Panel>
            <PanelResizeHandle />
            <Panel defaultSize={25} minSize={15} collapsible>
              <TerrainPanel />
            </Panel>
          </PanelGroup>
        </div>
      </div>
    </MapProvider>
  );
}
