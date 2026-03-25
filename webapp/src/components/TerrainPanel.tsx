/**
 * TerrainPanel — 3D terrain view using Babylon.js.
 *
 * Lazy-initializes on first panel expand. Shows a static thumbnail until interaction.
 * Separate canvas from deck.gl — never shares a WebGL context.
 */

import { useEffect, useRef, useState } from "react";
import {
  Engine,
  Scene,
  ArcRotateCamera,
  HemisphericLight,
  Vector3,
  MeshBuilder,
  StandardMaterial,
  Color3,
  Color4,
} from "@babylonjs/core";

export function TerrainPanel() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const engineRef = useRef<Engine | null>(null);
  const [initialized, setInitialized] = useState(false);

  useEffect(() => {
    if (!canvasRef.current || initialized) return;

    const canvas = canvasRef.current;
    const engine = new Engine(canvas, true, {
      preserveDrawingBuffer: true,
      stencil: true,
    });
    engineRef.current = engine;

    const scene = new Scene(engine);
    scene.clearColor = new Color4(0.04, 0.04, 0.08, 1.0);

    // Camera
    const camera = new ArcRotateCamera(
      "camera",
      -Math.PI / 2,
      Math.PI / 3,
      50,
      Vector3.Zero(),
      scene
    );
    camera.attachControl(canvas, true);
    camera.lowerRadiusLimit = 10;
    camera.upperRadiusLimit = 200;

    // Lighting
    const light = new HemisphericLight("light", new Vector3(0, 1, 0.3), scene);
    light.intensity = 0.8;

    // Placeholder terrain (wireframe ground plane)
    const ground = MeshBuilder.CreateGround(
      "terrain",
      { width: 100, height: 100, subdivisions: 50 },
      scene
    );
    const groundMat = new StandardMaterial("terrainMat", scene);
    groundMat.diffuseColor = new Color3(0.1, 0.15, 0.25);
    groundMat.wireframe = true;
    ground.material = groundMat;

    // Render loop
    engine.runRenderLoop(() => {
      scene.render();
    });

    // Resize handling
    const resizeObserver = new ResizeObserver(() => {
      engine.resize();
    });
    resizeObserver.observe(canvas.parentElement ?? canvas);

    setInitialized(true);

    return () => {
      resizeObserver.disconnect();
      engine.dispose();
      engineRef.current = null;
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="terrain-panel" style={{ width: "100%", height: "100%" }}>
      <canvas ref={canvasRef} className="terrain-canvas" />
    </div>
  );
}
