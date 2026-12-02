/// <reference types="vitest/config" />
import { getViteConfig } from "astro/config";

export default getViteConfig({
  test: {
    include: ["src/**/*.test.{ts,tsx}"],
    // The site is static for now (the prototype in public/): no unit tests yet.
    passWithNoTests: true,
  },
});
