import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const backend = "http://127.0.0.1:8000";

// The frontend always calls same-origin /api/v1 and /uploads paths by default.
// Proxying them here means a phone or another laptop can use the Vite Network
// URL without changing the API address or CORS settings.
const proxy = {
  "/api": {
    target: backend,
    changeOrigin: true,
    xfwd: true
  },
  "/uploads": {
    target: backend,
    changeOrigin: true,
    xfwd: true
  }
};

export default defineConfig({
  plugins: [react()],
  build: {
    // Monaco is intentionally bundled locally and isolated in a lazy-loaded
    // exam chunk. Its size is expected, so do not flag it as a warning.
    chunkSizeWarningLimit: 3000
  },
  server: {
    host: "0.0.0.0",
    port: 5173,
    strictPort: true,
    // Allow LAN IPs and machine hostnames during local development.
    allowedHosts: true,
    proxy
  },
  preview: {
    host: "0.0.0.0",
    port: 4173,
    strictPort: true,
    allowedHosts: true,
    proxy
  }
});
