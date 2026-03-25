/**
 * MapContext — shared state for the MapLibre map instance and viewport.
 *
 * Provides the map reference to all child components without prop drilling.
 * Also manages camera sync state between 2D and 3D panels.
 */

import {
  createContext,
  useContext,
  useState,
  type ReactNode,
} from "react";
import type maplibregl from "maplibre-gl";

interface ViewState {
  longitude: number;
  latitude: number;
  zoom: number;
  bearing: number;
  pitch: number;
}

interface MapContextValue {
  map: maplibregl.Map | null;
  setMap: (map: maplibregl.Map | null) => void;
  viewState: ViewState;
  setViewState: (vs: ViewState) => void;
  camerasLinked: boolean;
  setCamerasLinked: (linked: boolean) => void;
  selectedComid: number | null;
  setSelectedComid: (comid: number | null) => void;
  activeHuc: string | null;
  setActiveHuc: (huc: string | null) => void;
  traceResult: GeoJSON.FeatureCollection | null;
  setTraceResult: (fc: GeoJSON.FeatureCollection | null) => void;
}

const defaultViewState: ViewState = {
  longitude: -85.7,
  latitude: 37.8,
  zoom: 7,
  bearing: 0,
  pitch: 0,
};

const MapCtx = createContext<MapContextValue | null>(null);

export function MapProvider({ children }: { children: ReactNode }) {
  const [map, setMap] = useState<maplibregl.Map | null>(null);
  const [viewState, setViewState] = useState<ViewState>(defaultViewState);
  const [camerasLinked, setCamerasLinked] = useState(true);
  const [selectedComid, setSelectedComid] = useState<number | null>(null);
  const [activeHuc, setActiveHuc] = useState<string | null>(null);
  const [traceResult, setTraceResult] =
    useState<GeoJSON.FeatureCollection | null>(null);

  return (
    <MapCtx.Provider
      value={{
        map,
        setMap,
        viewState,
        setViewState,
        camerasLinked,
        setCamerasLinked,
        selectedComid,
        setSelectedComid,
        activeHuc,
        setActiveHuc,
        traceResult,
        setTraceResult,
      }}
    >
      {children}
    </MapCtx.Provider>
  );
}

export function useMapContext(): MapContextValue {
  const ctx = useContext(MapCtx);
  if (!ctx) throw new Error("useMapContext must be used within MapProvider");
  return ctx;
}
