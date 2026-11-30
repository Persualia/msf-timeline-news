import { fileURLToPath } from "node:url";

// The assets are versioned inside the backend package so they ship in its wheel.
export const ASSETS_DIR = fileURLToPath(
  new URL("../../backend/src/msf_timeline_news/infrastructure/paper/assets/", import.meta.url),
);
