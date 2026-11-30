// Locator maps for the front page: one orthographic globe per place name used by msf.es,
// centred on the place, as SVG path data. Geometry: Natural Earth (public domain) through
// world-atlas; Spanish names through i18n-iso-countries plus the manual aliases below.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";

import { geoArea, geoCentroid, geoGraticule, geoOrthographic, geoPath } from "d3-geo";
import { feature } from "topojson-client";
import { presimplify, quantile, simplify } from "topojson-simplify";

import { ASSETS_DIR } from "./paths.mjs";

const require = createRequire(import.meta.url);
const isoCountries = require("i18n-iso-countries");
isoCountries.registerLocale(require("i18n-iso-countries/langs/es.json"));

// Every value of the `countries` table (the `pais_puesto` field of msf.es), which mixes
// countries with regions. Keep in sync with: SELECT name FROM countries ORDER BY name.
const PLACE_NAMES = readFileSync(new URL("./place-names.txt", import.meta.url), "utf8")
  .split("\n")
  .map((line) => line.trim())
  .filter(Boolean);

// Names i18n-iso-countries does not know, as ISO 3166-1 alpha-2 codes.
const COUNTRY_ALIASES = {
  "Antigua República Yugoslava de Macedonia": "MK",
  "Arabia Saudí": "SA",
  Benín: "BJ",
  "Bosnia Herzegovina": "BA",
  Botsuana: "BW",
  "Corea del Norte": "KP",
  "Guinea-Bissau": "GW",
  Irak: "IQ",
  Laos: "LA",
  Mali: "ML",
  "Papúa Nueva Guinea": "PG",
  Qatar: "QA",
  "República Democrática del Congo": "CD",
  "República del Congo": "CG",
  "Santo Tomé": "ST",
  Siria: "SY",
};

// Regions without borders of their own: a globe centred on [longitude, latitude] with a marker.
const REGIONS = {
  Balcanes: [20.5, 43.5],
  Mediterráneo: [17, 36],
  // Andaman Sea: the route of the boats fleeing Myanmar and Bangladesh.
  "Migración sureste Asia": [96, 9],
  "Unión Europea": [10, 50],
};

const VIEW = 200; // viewBox side; coordinates are rounded to integers
const RADIUS = 96;
// Below this projected size (viewBox units) a filled country is hard to spot: add a marker.
const SMALL_COUNTRY = 14;

/** Topology simplified to the detail a ~3 cm globe can show. */
function simplified(file, keep) {
  const topology = presimplify(require(file));
  return simplify(topology, quantile(topology, keep));
}

const world = simplified("world-atlas/countries-110m.json", 0.07);
const land = feature(world, world.objects.land);
const coarse = new Map(feature(world, world.objects.countries).features.map((f) => [f.id, f]));
// Small states are missing from the 1:110m data.
const detailedWorld = simplified("world-atlas/countries-50m.json", 0.3);
const detailed = new Map(
  feature(detailedWorld, detailedWorld.objects.countries).features.map((f) => [f.id, f]),
);
const graticule = geoGraticule().step([30, 30])();

function countryFeature(name) {
  const alpha2 = COUNTRY_ALIASES[name] ?? isoCountries.getAlpha2Code(name, "es");
  if (!alpha2) return undefined;
  const id = isoCountries.alpha2ToNumeric(alpha2);
  return coarse.get(id) ?? detailed.get(id);
}

/** Centroid of the largest polygon, so overseas territories do not pull the globe away. */
function mainCentroid(geometry) {
  if (geometry.type !== "MultiPolygon") return geoCentroid(geometry);
  const polygons = geometry.coordinates.map((coordinates) => ({ type: "Polygon", coordinates }));
  return geoCentroid(polygons.reduce((a, b) => (geoArea(b) > geoArea(a) ? b : a)));
}

const maps = {};
const unmapped = [];
for (const name of PLACE_NAMES) {
  const country = countryFeature(name);
  const center = country ? mainCentroid(country.geometry) : REGIONS[name];
  if (!center) {
    unmapped.push(name);
    continue;
  }
  const projection = geoOrthographic()
    .rotate([-center[0], -center[1]])
    .translate([VIEW / 2, VIEW / 2])
    .scale(RADIUS)
    .clipAngle(90)
    .precision(6);
  const path = geoPath(projection).digits(0);
  const entry = { land: path(land), graticule: path(graticule) };
  if (country) {
    entry.country = path(country);
    const [[x0, y0], [x1, y1]] = path.bounds(country);
    entry.marker = Math.max(x1 - x0, y1 - y0) < SMALL_COUNTRY;
  } else {
    entry.marker = true;
  }
  maps[name] = entry;
}

mkdirSync(ASSETS_DIR, { recursive: true });
const output = { view: VIEW, radius: RADIUS, maps };
const json = JSON.stringify(output);
writeFileSync(join(ASSETS_DIR, "locator-maps.json"), json + "\n");
console.log(`maps: ${Object.keys(maps).length}/${PLACE_NAMES.length}, ${json.length} bytes`);
if (unmapped.length) console.log(`without map: ${unmapped.join(", ")}`);
