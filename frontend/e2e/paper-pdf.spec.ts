import { execFileSync } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

import { expect, test } from "@playwright/test";
import { getDocument } from "pdfjs-dist/legacy/build/pdf.mjs";

/**
 * The front page as Gotenberg will see it: the backend renders a sample edition (no database),
 * Chromium prints it with the same options, and the resulting PDF is inspected. Only a real
 * browser can tell whether links survive, pages do not spill and photo frames keep their shape.
 */

const BACKEND_DIR = fileURLToPath(new URL("../../backend", import.meta.url));
// CSS pixels (1/96 in) to PDF points (1/72 in).
const PT_PER_PX = 72 / 96;
// Photos keep their natural proportion within this tolerance.
const RATIO_TOLERANCE = 0.02;
// Where the advert links to: the sample is rendered without campaign tags.
const ADVERT_URL = "https://www.msf.es/que-puedo-hacer-yo/socio";

interface Sample {
  pages: number;
  urls: string[];
  adverts: number[];
}

interface Link {
  page: number;
  url: string;
  rect: [number, number, number, number];
}

function renderSample(count: number): { file: string; sample: Sample } {
  const file = join(mkdtempSync(join(tmpdir(), "msf-times-")), `sample-${count}.html`);
  const stdout = execFileSync(
    "uv",
    ["run", "python", "-m", "tests.sample_paper", file, `${count}`],
    {
      cwd: BACKEND_DIR,
      encoding: "utf8",
    },
  );
  return { file, sample: JSON.parse(stdout) as Sample };
}

async function pdfLinks(
  pdf: Uint8Array,
): Promise<{ pageSizes: [number, number][]; links: Link[] }> {
  const document = await getDocument({ data: new Uint8Array(pdf), useSystemFonts: true }).promise;
  const pageSizes: [number, number][] = [];
  const links: Link[] = [];
  for (let number = 1; number <= document.numPages; number++) {
    const page = await document.getPage(number);
    const [x0, y0, x1, y1] = page.view as [number, number, number, number];
    pageSizes.push([x1 - x0, y1 - y0]);
    for (const annotation of await page.getAnnotations()) {
      if (annotation.subtype === "Link" && typeof annotation.url === "string") {
        links.push({ page: number - 1, url: annotation.url, rect: annotation.rect });
      }
    }
  }
  return { pageSizes, links };
}

// One story (poster), few, a full page, a dense page (two blocks of briefs) and inside pages
// (the last one with the half-page advert).
for (const count of [1, 3, 9, 15, 20, 28]) {
  test(`paper with ${count} stories prints with working links and whole photos`, async ({
    page,
  }) => {
    const { file, sample } = renderSample(count);
    // The sample photos do not exist: frames, reserves and links must hold without them.
    await page.route(
      (url) => url.protocol !== "file:",
      (route) => route.abort(),
    );
    await page.setViewportSize({ width: 1123, height: 1588 });
    await page.goto(pathToFileURL(file).href);
    await page.evaluate(() => document.fonts.ready);

    // Every photo frame has the proportion of its photo and lies whole inside its sheet.
    const frames = await page.locator(".photo__frame").evaluateAll((elements) =>
      elements.map((element) => {
        const frame = element as HTMLElement;
        const rect = frame.getBoundingClientRect();
        const sheet = (frame.closest(".sheet") as HTMLElement).getBoundingClientRect();
        const clip = (frame.closest(".story, .archive") as HTMLElement).getBoundingClientRect();
        const [width, height] = frame.style.aspectRatio.split("/").map(Number) as [number, number];
        return {
          deviation: rect.width / rect.height / (width / height) - 1,
          inside:
            rect.top >= clip.top - 1 &&
            rect.bottom <= clip.bottom + 1 &&
            rect.left >= sheet.left - 1 &&
            rect.right <= sheet.right + 1,
        };
      }),
    );
    expect(frames.length).toBeGreaterThan(0);
    for (const frame of frames) {
      expect(Math.abs(frame.deviation)).toBeLessThan(RATIO_TOLERANCE);
      expect(frame.inside).toBe(true);
    }

    // Every story and brief keeps its jump line to msf.es, and no clipping box (story, copy,
    // list or archive columns) hides it: the text is cut before the link is.
    const jumps = await page.locator("article, li.brief").evaluateAll((articles) =>
      articles.map((article) => {
        const jump = article.querySelector(".jump, .brief__jump");
        if (!jump) return { story: article.className, visible: false };
        const rect = jump.getBoundingClientRect();
        let visible = rect.height > 0;
        for (let box = jump.parentElement; box && visible; box = box.parentElement) {
          if (getComputedStyle(box).overflow === "visible") continue;
          const clip = box.getBoundingClientRect();
          visible =
            rect.top >= clip.top - 0.5 &&
            rect.bottom <= clip.bottom + 0.5 &&
            rect.left >= clip.left - 0.5 &&
            rect.right <= clip.right + 0.5;
        }
        return { story: article.className, visible };
      }),
    );
    expect(jumps.length).toBeGreaterThan(0);
    for (const jump of jumps) {
      expect(jump.visible, jump.story).toBe(true);
    }
    // Briefs link with the arrow alone, named for screen readers.
    for (const brief of await page.locator("li.brief").all()) {
      const title = brief.locator(".brief__title");
      const arrow = brief.locator("a.brief__jump");
      await expect(arrow).toHaveAttribute("href", (await title.getAttribute("href")) ?? "");
      await expect(arrow).toHaveAccessibleName(`Sigue en msf.es: ${await title.innerText()}`);
      await expect(arrow.locator("svg.arrow")).toHaveCount(1);
      await expect(brief).not.toContainText("Sigue en msf.es", { ignoreCase: true });
    }

    // No headline clips its own letters: a box overflows either not at all or by whole lines
    // that the clamp cut on purpose, never by the descenders of its last line.
    const headlines = await page.locator(".headline").evaluateAll((elements) =>
      elements.map((element) => {
        const overflow = element.scrollHeight - element.clientHeight;
        const line = parseFloat(getComputedStyle(element).lineHeight);
        return { text: element.textContent, overflow, line };
      }),
    );
    for (const { text, overflow, line } of headlines) {
      expect(overflow <= 1 || overflow >= line / 2, `${text}: ${overflow}px`).toBe(true);
    }

    // Every advert is named for screen readers and lies whole inside its sheet, call to action
    // included.
    const adverts = await page.locator("aside.advert").evaluateAll((elements) =>
      elements.map((element) => {
        const rect = element.getBoundingClientRect();
        const sheet = element.closest(".sheet") as HTMLElement;
        const box = sheet.getBoundingClientRect();
        const cta = (
          element.querySelector(".advert__cta a") as HTMLElement
        ).getBoundingClientRect();
        return {
          page: [...document.querySelectorAll(".sheet")].indexOf(sheet),
          label: element.getAttribute("aria-label"),
          inside:
            rect.height > 0 &&
            rect.top >= box.top - 1 &&
            rect.bottom <= box.bottom + 1 &&
            cta.height > 0 &&
            cta.top >= rect.top &&
            cta.bottom <= rect.bottom &&
            cta.right <= rect.right,
        };
      }),
    );
    expect(adverts.map((advert) => advert.page)).toEqual(sample.adverts);
    for (const advert of adverts) {
      expect(advert.label).toBe("Anuncio");
      expect(advert.inside).toBe(true);
    }

    // Where each anchor is on the paper: sheet number and centre, in CSS pixels from its sheet.
    const anchors = await page.locator("a[href]").evaluateAll((elements) =>
      elements.map((element) => {
        const anchor = element as HTMLAnchorElement;
        const sheet = anchor.closest(".sheet") as HTMLElement;
        const origin = sheet.getBoundingClientRect();
        // Headlines wrap: take the first line box rather than the bounding box.
        const box = anchor.getClientRects()[0] ?? anchor.getBoundingClientRect();
        return {
          href: anchor.href,
          kind: anchor.className || anchor.parentElement?.className || "",
          page: [...document.querySelectorAll(".sheet")].indexOf(sheet),
          x: box.left + box.width / 2 - origin.left,
          y: box.top + box.height / 2 - origin.top,
        };
      }),
    );

    const pdf = await page.pdf({
      preferCSSPageSize: true,
      printBackground: true,
      margin: { top: 0, right: 0, bottom: 0, left: 0 },
    });
    const { pageSizes, links } = await pdfLinks(pdf);

    // One PDF page per sheet, A3 portrait.
    expect(pageSizes).toHaveLength(sample.pages);
    for (const [width, height] of pageSizes) {
      expect(Math.round((width / 72) * 25.4)).toBe(297);
      expect(Math.round((height / 72) * 25.4)).toBe(420);
    }

    // Links are absolute https URLs of msf.es news, inside the page, at least one per story;
    // besides those of the adverts, on the sheets that print one.
    const advertLinks = links.filter((link) => link.url === ADVERT_URL);
    expect([...new Set(advertLinks.map((link) => link.page))]).toEqual(sample.adverts);
    const storyLinks = links.filter((link) => link.url !== ADVERT_URL);
    expect(storyLinks.length).toBeGreaterThanOrEqual(sample.urls.length);
    for (const link of links) {
      if (link.url !== ADVERT_URL) {
        expect(link.url).toMatch(/^https:\/\/www\.msf\.es\/noticia\/[\w-]+$/);
      }
      const [width, height] = pageSizes[link.page] as [number, number];
      const [x0, y0, x1, y1] = link.rect;
      expect(Math.min(x0, x1)).toBeGreaterThanOrEqual(0);
      expect(Math.min(y0, y1)).toBeGreaterThanOrEqual(0);
      expect(Math.max(x0, x1)).toBeLessThanOrEqual(width);
      expect(Math.max(y0, y1)).toBeLessThanOrEqual(height);
    }
    expect(new Set(storyLinks.map((link) => link.url))).toEqual(new Set(sample.urls));

    // Every anchor of the document (headline, photo, map, jump line, brief, archive item) is a
    // link annotation of the PDF, at the same place and to the same news item.
    const kinds = new Set<string>();
    for (const anchor of anchors) {
      const [, pageHeight] = pageSizes[anchor.page] as [number, number];
      const x = anchor.x * PT_PER_PX;
      const y = pageHeight - anchor.y * PT_PER_PX;
      const hit = links.some(
        ({ page: linkPage, url, rect: [x0, y0, x1, y1] }) =>
          linkPage === anchor.page &&
          url === anchor.href &&
          x >= Math.min(x0, x1) - 1 &&
          x <= Math.max(x0, x1) + 1 &&
          y >= Math.min(y0, y1) - 1 &&
          y <= Math.max(y0, y1) + 1,
      );
      expect(hit, `${anchor.kind} -> ${anchor.href}`).toBe(true);
      kinds.add(anchor.kind);
    }
    expect([...kinds]).toEqual(
      expect.arrayContaining(["headline hl-1", "photo__frame", "map-link", "jump"]),
    );
  });
}
