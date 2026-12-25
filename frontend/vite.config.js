import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
const proxy = {
  "/api": {
    target: process.env.API_PROXY || "http://127.0.0.1:8000",
    changeOrigin: true,
  },
};
export default defineConfig({
  plugins: [react()],
  server: { host: "127.0.0.1", proxy },
  preview: { proxy },
  test: { environment: "jsdom", globals: true, maxWorkers: 2, minWorkers: 1 },
});
