import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

const apiTarget = process.env.VITE_DEV_API_TARGET || "http://127.0.0.1:8000";

const REACT_VENDOR = /node_modules\/(react|react-dom|react-router|react-router-dom|scheduler|@remix-run)\//;
const RECHARTS_SUPPORT =
  /node_modules\/(recharts-scale|victory-vendor|react-smooth|react-transition-group|decimal\.js-light|eventemitter3|fast-equals|tiny-invariant|clsx|prop-types|react-is)\//;

// Group node_modules into a few stable vendor chunks so no single chunk trips the size warning.
// Recharts is isolated (and split in two) because it is the heaviest dependency.
const vendorChunk = (id) => {
  if (!id.includes("node_modules")) return undefined;
  if (REACT_VENDOR.test(id)) return "react-vendor";
  if (/node_modules\/recharts\//.test(id)) {
    return /\/(cartesian|polar|chart)\//.test(id) ? "recharts-charts" : "recharts-core";
  }
  if (RECHARTS_SUPPORT.test(id)) return "recharts-support";
  if (/node_modules\/(d3-[^/]+|internmap)\//.test(id)) return "d3";
  if (/node_modules\/lodash/.test(id)) return "lodash";
  return undefined;
};

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/health": { target: apiTarget, changeOrigin: true },
      "/api/v1": { target: apiTarget, changeOrigin: true },
    },
  },
  build: {
    chunkSizeWarningLimit: 250,
    rollupOptions: { output: { manualChunks: vendorChunk } },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.js"],
    css: false,
    coverage: { provider: "v8", include: ["src/**/*.{js,jsx}"], exclude: ["src/test/**", "src/main.jsx"] },
  },
});
