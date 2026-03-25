import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { resolve } from "path";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": resolve(__dirname, "src"),
    },
  },
  server: {
    port: 5173,
    host: "0.0.0.0",
    proxy: {
      "/hydro": "http://localhost:8000",
      "/data": "http://localhost:8000",
      "/compute": "http://localhost:8000",
      "/scenario": "http://localhost:8000",
    },
  },
  build: {
    target: "esnext",
    sourcemap: true,
  },
});
