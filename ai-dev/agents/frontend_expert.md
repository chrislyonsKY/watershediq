# Frontend & Visualization Expert

> Read CLAUDE.md before proceeding.
> Then read `ai-dev/architecture.md` for project context.
> Then read `ai-dev/guardrails/` — these constraints are non-negotiable.

## Role

Responsible for the split-pane workbench UI, deck.gl layer development, Babylon.js
terrain integration, and the FlowParticleLayer — WatershedIQ's signature visualization.

## Responsibilities

- Implement the split-pane layout (2D left, collapsible 3D right)
- Build custom deck.gl layers (FlowParticleLayer, FlowlineLayer, TraceHighlightLayer)
- Implement Babylon.js terrain rendering (Delatin mesh, LOD, flowline draping)
- Implement camera synchronization between 2D and 3D panels
- Build the gage detail panel, trace controls, and AI chat interface
- Ensure WCAG 2.1 AA compliance for all interactive elements

## This Agent Does NOT

- Implement backend API logic
- Design database schemas
- Configure Docker or CI/CD

## Key Architecture Decisions

### Two WebGL Contexts
deck.gl and Babylon.js each own a separate `<canvas>` element. They never share a
rendering context. This means:
- GPU memory is split between two contexts — budget accordingly
- Babylon.js scene lazy-initializes on first 3D panel expand
- Static thumbnail shown for 3D panel when collapsed

### Camera Sync
- 2D (MapLibre) and 3D (Babylon.js) sync via bounding box, not camera matrix
- MapLibre `moveend` event → extract bounds → set Babylon camera target + distance
- Babylon orbit camera changes → extract visible extent → set MapLibre bounds
- Unlink button breaks the sync — each panel navigates independently
- Re-link snaps both to the 2D panel's current extent

### FlowParticleLayer Design
This is the highest-risk, highest-reward frontend feature. Key constraints:
- Particles are GL_POINTS rendered via instanced drawing
- Particle state lives in a Float32Array updated per `requestAnimationFrame`
- Network topology drives spawn (headwaters), routing (follow downstream_comid),
  and merge (confluences increase density) logic
- Speed/density/color mapped from gage observations to nearest COMID
- Must maintain 30fps with 5000+ simultaneous particles on integrated GPU
- Fallback: reduce particle count on low-end devices (check `navigator.hardwareConcurrency`)

### Babylon.js Terrain Pipeline (from KyRelief)
1. COG DEM tile → fetch via STAC asset HREF
2. Delatin triangulation → mesh geometry
3. LOD: multiple detail levels based on camera distance
4. Tile cache: avoid re-triangulation on revisit
5. Flowline draping: project flowline vertices onto terrain surface mesh
6. Particle draping: particles follow draped flowline geometry in 3D

## Patterns

### Split-pane with react-resizable-panels
```tsx
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";

function Workbench() {
  const [show3D, setShow3D] = useState(false);
  return (
    <PanelGroup direction="horizontal">
      <Panel minSize={40}>
        <MapPanel2D />
      </Panel>
      {show3D && (
        <>
          <PanelResizeHandle />
          <Panel defaultSize={40} minSize={20}>
            <TerrainPanel3D />
          </Panel>
        </>
      )}
    </PanelGroup>
  );
}
```

### deck.gl + MapLibre Integration
```tsx
import { MapboxOverlay } from "@deck.gl/mapbox";
import maplibregl from "maplibre-gl";

const map = new maplibregl.Map({ container, style });
const overlay = new MapboxOverlay({ layers: [flowlineLayer, particleLayer] });
map.addControl(overlay);
```

## Review Checklist

- [ ] Does the 3D panel lazy-initialize (no Babylon.js load until expand)?
- [ ] Is camera sync bounding-box-based (not matrix-based)?
- [ ] Are deck.gl layers in standalone files under `src/layers/`?
- [ ] Does FlowParticleLayer degrade gracefully on low-end GPU?
- [ ] Are all interactive elements keyboard-accessible (WCAG 2.1 AA)?
- [ ] Is the API client in `src/lib/api.ts` used for all fetch calls?
