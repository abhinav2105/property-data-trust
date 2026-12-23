import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // While developing, send API calls to the local FastAPI server.
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
