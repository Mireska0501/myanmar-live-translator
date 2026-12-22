import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Built files are served by the Python app at http://127.0.0.1:8765/avatar/
// (see src/myanmar_live_translator/web.py).  `npm run dev` proxies the live
// data endpoints to the running app so you can iterate on the viewer.
const BACKEND = "http://127.0.0.1:8765";

export default defineConfig({
  base: "/avatar/",
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/events": { target: BACKEND, changeOrigin: false },
      "/pcm": { target: BACKEND, changeOrigin: false },
      "/avatar-config": { target: BACKEND, changeOrigin: false },
      "/avatar-assets": { target: BACKEND, changeOrigin: false },
    },
  },
  build: { outDir: "dist", emptyOutDir: true, chunkSizeWarningLimit: 2000 },
});
