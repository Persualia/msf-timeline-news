// @ts-check
import { defineConfig } from "astro/config";
import react from "@astrojs/react";
import tailwindcss from "@tailwindcss/vite";

const apiProxyTarget = process.env.API_PROXY_TARGET ?? "http://127.0.0.1:8000";

/**
 * The site root is the prototype, a static page in `public/index.html` (written by
 * tools/artifact-msf-times/build.py). `astro build` copies it to `dist/index.html`, which static
 * hosts serve at `/`; the dev server only serves public files by their exact path, so `/` (with
 * the tab's `?date=&paper=` query) is rewritten to it.
 * @type {import("astro").AstroIntegration}
 */
const publicIndexAtRoot = {
  name: "public-index-at-root",
  hooks: {
    "astro:server:setup": ({ server }) => {
      server.middlewares.use((req, _res, next) => {
        if (req.url === "/" || req.url?.startsWith("/?")) {
          req.url = `/index.html${req.url.slice(1)}`;
        }
        next();
      });
    },
  },
};

// https://astro.build/config
export default defineConfig({
  integrations: [react(), publicIndexAtRoot],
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
