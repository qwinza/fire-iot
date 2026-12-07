import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const backendHttp = env.VITE_PROXY_TARGET || "http://127.0.0.1:8000";
  const backendWs = backendHttp.replace(/^http/, "ws");

  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: {
        "/api": {
          target: backendHttp,
          changeOrigin: true,
        },
        "/video_feed": {
          target: backendHttp,
          changeOrigin: true,
        },
        "/snapshots": {
          target: backendHttp,
          changeOrigin: true,
        },
        "/ws": {
          target: backendWs,
          ws: true,
          changeOrigin: true,
        },
      },
    },
  };
});
