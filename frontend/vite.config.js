import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// In development, /api requests are forwarded to the FastAPI server (VITE_DEV_PROXY_TARGET).
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");
  return {
    plugins: [react()],
    server: {
      port: 5173,
      strictPort: true,
      proxy: { "/api": env.VITE_DEV_PROXY_TARGET || "http://localhost:8000" },
    },
    test: { environment: "node" },
  };
});
