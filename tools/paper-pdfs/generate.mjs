// Prints msf-times-pdf/<sepia|blanco>/msf-times-MM-DD.pdf for each of the 366 month-days with the Chromium that
// the frontend's Playwright already installs (no Gotenberg, no extra dependencies).
//
// Env:
//   YEAR            year of every date except 02-29 (default: current year in Europe/Madrid)
//   LEAP            year used for 02-29 (default: first leap year >= YEAR)
//   FORCE=1         regenerate files that already exist
//   ONLY=MM-DD      generate a single day
//   PAPER           sepia (default) or white; written to msf-times-pdf/sepia or msf-times-pdf/blanco
//   PAPER_BASE_URL  backend serving /api/on-this-day/paper (default http://127.0.0.1:8000)
import { existsSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("../../", import.meta.url));
const { chromium } = createRequire(`${ROOT}frontend/package.json`)(
  "@playwright/test",
);

const env = (name) => process.env[name] || undefined;
const isLeap = (y) => (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;

function currentMadridYear() {
  return Number(
    new Intl.DateTimeFormat("en", {
      timeZone: "Europe/Madrid",
      year: "numeric",
    }).format(),
  );
}

function nextLeapYear(from) {
  let y = from;
  while (!isLeap(y)) y++;
  return y;
}

// Every month-day of a leap year, "01-01" .. "12-31", including "02-29".
function monthDays() {
  const days = [];
  for (
    let d = new Date(Date.UTC(2028, 0, 1));
    d.getUTCFullYear() === 2028;
    d.setUTCDate(d.getUTCDate() + 1)
  ) {
    days.push(d.toISOString().slice(5, 10));
  }
  return days;
}

function fail(message) {
  console.error(message);
  process.exit(1);
}

const YEAR = Number(env("YEAR") ?? currentMadridYear());
const LEAP = Number(env("LEAP") ?? nextLeapYear(YEAR));
const FORCE = env("FORCE") === "1";
const ONLY = env("ONLY");
// Folder names are the Spanish ones; the backend's paper values are English.
const PAPER_DIRS = { sepia: "sepia", white: "blanco" };
const PAPER = env("PAPER") ?? "sepia";
if (!(PAPER in PAPER_DIRS))
  fail(`PAPER must be sepia or white, got "${PAPER}"`);
const OUT_DIR = `${ROOT}msf-times-pdf/${PAPER_DIRS[PAPER]}`;
const BASE_URL = (env("PAPER_BASE_URL") ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

if (!Number.isInteger(YEAR))
  fail(`YEAR must be a year, got "${process.env.YEAR}"`);
if (!Number.isInteger(LEAP) || !isLeap(LEAP))
  fail(`LEAP must be a leap year, got "${process.env.LEAP}"`);

const allDays = monthDays();
if (ONLY && !allDays.includes(ONLY))
  fail(`ONLY must be a month-day like 11-20, got "${ONLY}"`);

try {
  const res = await fetch(`${BASE_URL}/api/health`, {
    signal: AbortSignal.timeout(5_000),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
} catch (e) {
  fail(
    `Backend not reachable at ${BASE_URL}/api/health (${e.message}). Start it with \`make start\`.`,
  );
}

const pdfPath = (md) => `${OUT_DIR}/msf-times-${md}.pdf`;
const todo = allDays.filter(
  (md) => (!ONLY || md === ONLY) && (FORCE || !existsSync(pdfPath(md))),
);

mkdirSync(OUT_DIR, { recursive: true });
console.log(
  `${todo.length} day(s) to print, PAPER=${PAPER}, YEAR=${YEAR} (02-29 uses ${LEAP}), from ${BASE_URL} into ${OUT_DIR}`,
);

const browser = await chromium.launch();
let failedDays = 0;
let daysWithoutPhoto = 0;

for (const md of todo) {
  const page = await browser.newPage();
  // msf.es answers 403 to some photos; the page falls back to the locator map, so only report them.
  const failedPhotos = [];
  page.on("requestfailed", (r) =>
    failedPhotos.push(`${r.failure()?.errorText ?? "failed"} ${r.url()}`),
  );
  page.on("response", (r) => {
    if (r.status() >= 400) failedPhotos.push(`${r.status()} ${r.url()}`);
  });

  try {
    const date = `${md === "02-29" ? LEAP : YEAR}-${md}`;
    await page.goto(
      `${BASE_URL}/api/on-this-day/paper?date=${date}&paper=${PAPER}`,
      {
        waitUntil: "networkidle",
        timeout: 90_000,
      },
    );
    await page.emulateMedia({ media: "print" });
    await page.pdf({
      path: pdfPath(md),
      preferCSSPageSize: true,
      printBackground: true,
      margin: { top: 0, right: 0, bottom: 0, left: 0 },
    });
    if (failedPhotos.length) daysWithoutPhoto++;
    console.log(
      `ok   ${md}${failedPhotos.length ? ` (${failedPhotos.length} failed request(s))` : ""}`,
    );
    for (const line of failedPhotos) console.log(`       ${line}`);
  } catch (e) {
    failedDays++;
    console.log(`FAIL ${md}: ${e.message.split("\n")[0]}`);
  } finally {
    await page.close();
  }
}

await browser.close();
console.log(
  `done: ${todo.length - failedDays} generated, ${failedDays} failed, ${daysWithoutPhoto} with some photo not loaded`,
);
process.exitCode = failedDays ? 1 : 0;
