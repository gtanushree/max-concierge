import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The page only ever talks to its own origin; Vite passes /api on to the Python backend.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5180,
    strictPort: true,
    proxy: {
      "/api": { target: "http://127.0.0.1:8000", rewrite: (path) => path.replace(/^\/api/, "") },
    },
  },
});
