// @ts-check
import { defineConfig } from "astro/config";
import react from "@astrojs/react";
import tailwindcss from "@tailwindcss/vite";

const apiProxyTarget = process.env.API_PROXY_TARGET ?? "http://127.0.0.1:8000";

// https://astro.build/config
export default defineConfig({
  integrations: [react()],
  server: {
    port: Number(process.env.FRONTEND_PORT ?? 4321),
  },
  vite: {
    plugins: [tailwindcss()],
    server: {
      // Fail instead of silently moving to another port (`make start` frees the port first).
      strictPort: true,
      // Same-origin /api in dev mirrors the reverse proxy used in production (see nginx.conf.template).
      proxy: {
        "/api": { target: apiProxyTarget, changeOrigin: true },
      },
    },
  },
});
