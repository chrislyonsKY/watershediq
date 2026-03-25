/**
 * WatershedIQ — frontend entry point.
 *
 * Split-pane workbench:
 * - Left: 2D analysis map (deck.gl + MapLibre GL JS)
 * - Right: 3D terrain view (Babylon.js, collapsible)
 */

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./components/App";
import "./styles/index.css";

const root = document.getElementById("root");
if (!root) throw new Error("Root element not found");

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>
);
