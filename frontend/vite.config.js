import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/health": "http://127.0.0.1:8000",
      "/ready": "http://127.0.0.1:8000",
      "/logs": "http://127.0.0.1:8000",
      "/metrics": "http://127.0.0.1:8000",
      "/analyze": "http://127.0.0.1:8000",
      "/alerts": "http://127.0.0.1:8000",
      "/mock-webhook": "http://127.0.0.1:8000",
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});
