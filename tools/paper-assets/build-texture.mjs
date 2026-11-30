// Procedural paper grain: a small seamless grey+alpha PNG tile (mottling, specks and fibres).
// Deterministic (seeded PRNG) and dependency-free, so the output is reproducible byte for byte.
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { deflateSync } from "node:zlib";

import { ASSETS_DIR } from "./paths.mjs";

const SIZE = 192;
const DARK = 70; // warm ink once multiplied by the paper colour underneath
const LIGHT = 255;

function mulberry32(seed) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const random = mulberry32(20261120);

/** Seamless value noise: a random lattice of `cells` x `cells`, smoothly interpolated. */
function valueNoise(cells) {
  const lattice = Float32Array.from({ length: cells * cells }, random);
  const at = (x, y) => lattice[(y % cells) * cells + (x % cells)];
  const smooth = (t) => t * t * (3 - 2 * t);
  return (px, py) => {
    const x = (px / SIZE) * cells;
    const y = (py / SIZE) * cells;
    const x0 = Math.floor(x);
    const y0 = Math.floor(y);
    const tx = smooth(x - x0);
    const ty = smooth(y - y0);
    const top = at(x0, y0) * (1 - tx) + at(x0 + 1, y0) * tx;
    const bottom = at(x0, y0 + 1) * (1 - tx) + at(x0 + 1, y0 + 1) * tx;
    return top * (1 - ty) + bottom * ty;
  };
}

// Signed coverage per pixel: > 0 darkens, < 0 lightens.
const coverage = new Float32Array(SIZE * SIZE);
const mottle = valueNoise(6);
const grain = valueNoise(48);
for (let y = 0; y < SIZE; y++) {
  for (let x = 0; x < SIZE; x++) {
    const value = (mottle(x, y) - 0.5) * 0.09 + (grain(x, y) - 0.5) * 0.1 + (random() - 0.5) * 0.06;
    coverage[y * SIZE + x] = value;
  }
}

function plot(x, y, amount) {
  const index = (((Math.round(y) % SIZE) + SIZE) % SIZE) * SIZE + (((Math.round(x) % SIZE) + SIZE) % SIZE);
  coverage[index] += amount;
}

// Fibres: short, slightly curved strokes, mostly lighter than the sheet.
for (let i = 0; i < 90; i++) {
  let x = random() * SIZE;
  let y = random() * SIZE;
  let angle = random() * Math.PI * 2;
  const length = 5 + random() * 16;
  const amount = (random() < 0.65 ? -1 : 1) * (0.05 + random() * 0.07);
  for (let step = 0; step < length; step++) {
    plot(x, y, amount);
    angle += (random() - 0.5) * 0.35;
    x += Math.cos(angle);
    y += Math.sin(angle);
  }
}
// Specks of dirt.
for (let i = 0; i < 70; i++) plot(random() * SIZE, random() * SIZE, 0.08 + random() * 0.14);

// 8-bit grey + alpha scanlines, alpha quantised so the tile deflates well.
const raw = Buffer.alloc(SIZE * (1 + SIZE * 2));
for (let y = 0; y < SIZE; y++) {
  const row = y * (1 + SIZE * 2);
  for (let x = 0; x < SIZE; x++) {
    const value = coverage[y * SIZE + x];
    const alpha = Math.min(1, Math.abs(value));
    raw[row + 1 + x * 2] = value > 0 ? DARK : LIGHT;
    raw[row + 2 + x * 2] = Math.round(alpha * 32) * 8 > 255 ? 255 : Math.round(alpha * 32) * 8;
  }
}

const crcTable = Uint32Array.from({ length: 256 }, (_, n) => {
  for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1;
  return n >>> 0;
});
function crc32(buffer) {
  let crc = 0xffffffff;
  for (const byte of buffer) crc = crcTable[(crc ^ byte) & 0xff] ^ (crc >>> 8);
  return (crc ^ 0xffffffff) >>> 0;
}
function chunk(type, data) {
  const body = Buffer.concat([Buffer.from(type, "ascii"), data]);
  const length = Buffer.alloc(4);
  length.writeUInt32BE(data.length);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(body));
  return Buffer.concat([length, body, crc]);
}

const header = Buffer.alloc(13);
header.writeUInt32BE(SIZE, 0);
header.writeUInt32BE(SIZE, 4);
header.set([8, 4, 0, 0, 0], 8); // 8 bits, grey + alpha
const png = Buffer.concat([
  Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
  chunk("IHDR", header),
  chunk("IDAT", deflateSync(raw, { level: 9 })),
  chunk("IEND", Buffer.alloc(0)),
]);

mkdirSync(ASSETS_DIR, { recursive: true });
writeFileSync(join(ASSETS_DIR, "paper-grain.png"), png);
console.log(`texture: ${SIZE}x${SIZE}px, ${png.length} bytes`);
