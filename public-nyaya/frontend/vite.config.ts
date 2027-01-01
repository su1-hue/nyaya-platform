import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Dev proxy: forward /api/* to the backend so the SPA can use same-origin
// cookie auth (nl_session is HttpOnly + SameSite=Lax).
//
// The compose stack serves the API on ${NYAYA_API_PORT:-8000}; this box
// runs it on 8010 (port 8000 is taken by an unrelated service). Override
// with NYAYA_API_URL when pointing at a different backend.
const apiTarget = process.env.NYAYA_API_URL ?? "http://localhost:8010";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": {
        target: apiTarget,
        changeOrigin: true,
      },
    },
  },
});
