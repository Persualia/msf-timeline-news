// Copies the woff2 subsets the front page embeds from the @fontsource packages (all OFL-1.1)
// and writes the manifest the renderer turns into @font-face rules.
import { copyFileSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

import { ASSETS_DIR } from "./paths.mjs";

const require = createRequire(import.meta.url);

// family -> [weight, style] pairs actually used by paper.css.
const FACES = {
  "manufacturing-consent": { family: "Manufacturing Consent", variants: [[400, "normal"]] },
  "playfair-display": {
    family: "Playfair Display",
    variants: [
      [900, "normal"],
      [900, "italic"],
    ],
  },
  "old-standard-tt": {
    family: "Old Standard TT",
    variants: [
      [400, "normal"],
      [400, "italic"],
      [700, "normal"],
    ],
  },
  "league-gothic": { family: "League Gothic", variants: [[400, "normal"]] },
  "libre-caslon-text": {
    family: "Libre Caslon Text",
    variants: [
      [400, "normal"],
      [400, "italic"],
      [700, "normal"],
    ],
  },
  "im-fell-english": {
    family: "IM Fell English",
    variants: [
      [400, "normal"],
      [400, "italic"],
    ],
  },
};
const SUBSETS = ["latin", "latin-ext"];

const fontsDir = join(ASSETS_DIR, "fonts");
rmSync(fontsDir, { recursive: true, force: true });
mkdirSync(fontsDir, { recursive: true });

const manifest = [];
const licenses = [];
for (const [id, { family, variants }] of Object.entries(FACES)) {
  const packageDir = dirname(require.resolve(`@fontsource/${id}/package.json`));
  const metadata = JSON.parse(readFileSync(join(packageDir, "metadata.json"), "utf8"));
  const unicode = JSON.parse(readFileSync(join(packageDir, "unicode.json"), "utf8"));
  if (metadata.license.type !== "OFL-1.1") throw new Error(`${id}: unexpected license`);
  licenses.push(`${family} ${metadata.version} - ${metadata.license.attribution} (OFL-1.1)`);
  for (const subset of SUBSETS.filter((s) => metadata.subsets.includes(s))) {
    for (const [weight, style] of variants) {
      const file = `${id}-${subset}-${weight}-${style}.woff2`;
      copyFileSync(join(packageDir, "files", file), join(fontsDir, file));
      manifest.push({ family, weight, style, file, unicode_range: unicode[subset] });
    }
  }
}

writeFileSync(join(fontsDir, "fonts.json"), JSON.stringify(manifest, null, 2) + "\n");
writeFileSync(
  join(fontsDir, "LICENSES.txt"),
  "Fonts copied from the @fontsource packages by tools/paper-assets/build-fonts.mjs.\n" +
    "All of them are licensed under the SIL Open Font License 1.1 (https://openfontlicense.org).\n\n" +
    licenses.join("\n") +
    "\n",
);
console.log(`fonts: ${manifest.length} files`);
