/**
 * MapView — 2D analysis map with deck.gl + MapLibre GL JS.
 *
 * Initializes the MapLibre map and deck.gl overlay. Renders all analysis layers:
 * flowlines, gages, watershed boundaries, trace highlights, flow particles.
 */

import { useEffect, useRef, useCallback } from "react";
import maplibregl from "maplibre-gl";
import { Deck } from "@deck.gl/core";
import { useMapContext } from "@/context/MapContext";
import { useFlowlines } from "@/hooks/useFlowlines";
import { useStreamflow } from "@/hooks/useStreamflow";
import { createFlowlineLayer } from "@/layers/FlowlineLayer";
import { createWatershedLayer } from "@/layers/WatershedLayer";
import { createTraceHighlightLayer } from "@/layers/TraceHighlightLayer";
import {
  initParticles,
  tickParticles,
  createFlowParticleLayer,
  type FlowParticleState,
} from "@/layers/FlowParticleLayer";

export function MapView() {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const deckRef = useRef<Deck | null>(null);
  const particleState = useRef<FlowParticleState>({
    particles: [],
    paths: [],
  });
  const animFrameRef = useRef<number>(0);

  const { setMap, viewState, setViewState, selectedComid, traceResult } =
    useMapContext();
  const { flowlines } = useFlowlines();
  const { gages } = useStreamflow();

  // Initialize map and deck
  useEffect(() => {
    if (!containerRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: {
        version: 8,
        sources: {
          osm: {
            type: "raster",
            tiles: [
              "https://basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png",
            ],
            tileSize: 256,
            attribution: "&copy; CARTO, &copy; OpenStreetMap contributors",
          },
        },
        layers: [{ id: "osm", type: "raster", source: "osm" }],
      },
      center: [viewState.longitude, viewState.latitude],
      zoom: viewState.zoom,
      bearing: viewState.bearing,
      pitch: viewState.pitch,
    });

    map.addControl(new maplibregl.NavigationControl(), "top-right");
    map.addControl(
      new maplibregl.ScaleControl({ maxWidth: 200 }),
      "bottom-right"
    );

    const deck = new Deck({
      parent: containerRef.current,
      style: { position: "absolute", top: "0", left: "0" },
      initialViewState: {
        longitude: viewState.longitude,
        latitude: viewState.latitude,
        zoom: viewState.zoom,
        bearing: viewState.bearing,
        pitch: viewState.pitch,
      },
      controller: false,
      layers: [],
    });

    map.on("move", () => {
      const center = map.getCenter();
      const newVS = {
        longitude: center.lng,
        latitude: center.lat,
        zoom: map.getZoom(),
        bearing: map.getBearing(),
        pitch: map.getPitch(),
      };
      setViewState(newVS);
      deck.setProps({
        viewState: {
          longitude: newVS.longitude,
          latitude: newVS.latitude,
          zoom: newVS.zoom,
          bearing: newVS.bearing,
          pitch: newVS.pitch,
        },
      });
    });

    mapRef.current = map;
    deckRef.current = deck;
    setMap(map);

    return () => {
      cancelAnimationFrame(animFrameRef.current);
      deck.finalize();
      map.remove();
      setMap(null);
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Initialize particles when flowlines change
  useEffect(() => {
    particleState.current = initParticles(flowlines);
  }, [flowlines]);

  // Update layers when data changes
  const updateLayers = useCallback(() => {
    if (!deckRef.current) return;

    // Advance particles
    particleState.current = tickParticles(particleState.current, gages);

    const layers = [
      createFlowlineLayer(flowlines, { highlightComid: selectedComid }),
      createTraceHighlightLayer(traceResult, "upstream"),
      createWatershedLayer(null), // Will be populated when watershed is fetched
      createFlowParticleLayer(particleState.current),
    ].filter(Boolean);

    deckRef.current.setProps({ layers });

    animFrameRef.current = requestAnimationFrame(updateLayers);
  }, [flowlines, gages, selectedComid, traceResult]);

  // Start animation loop
  useEffect(() => {
    animFrameRef.current = requestAnimationFrame(updateLayers);
    return () => cancelAnimationFrame(animFrameRef.current);
  }, [updateLayers]);

  return <div ref={containerRef} className="map-container" />;
}
