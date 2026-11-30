import { useEffect, useRef, useState, type RefObject } from "react";

import { Skeleton } from "@/components/ui/skeleton";

// The paper is laid out in millimetres (A3 sheets); CSS pixels are 1/96 in.
const PX_PER_MM = 96 / 25.4;
const SHEET_WIDTH_MM = 297;
const SHEET_HEIGHT_MM = 420;

interface Props {
  src: string;
  title: string;
  /** Sheets of the document: the front page plus the inside pages. */
  pages: number;
  frameRef: RefObject<HTMLIFrameElement | null>;
}

/** The paper in an iframe at its real size, scaled down to the available width. */
export default function PaperPreview({ src, title, pages, frameRef }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState<number | null>(null);
  // Height in CSS pixels of the document the frame last loaded, measured from the document itself.
  const [loaded, setLoaded] = useState<{ src: string; height: number } | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const fit = () => setScale(Math.min(1, container.clientWidth / (SHEET_WIDTH_MM * PX_PER_MM)));
    fit();
    const observer = new ResizeObserver(fit);
    observer.observe(container);
    return () => observer.disconnect();
  }, []);

  const loading = loaded?.src !== src;
  // Until the new document reports its own height, the sheet count of the edition is the guess.
  const documentHeight = loading ? pages * SHEET_HEIGHT_MM * PX_PER_MM : loaded.height;
  const height = documentHeight * (scale ?? 0);

  return (
    <div
      ref={containerRef}
      className="relative w-full overflow-hidden rounded-lg border bg-neutral-200 shadow-sm dark:bg-neutral-800"
      style={{
        height: scale === null ? undefined : height,
        aspectRatio: scale === null ? "297 / 420" : undefined,
      }}
      aria-busy={loading}
    >
      {scale !== null && (
        <iframe
          ref={frameRef}
          src={src}
          title={title}
          onLoad={(event) => {
            // Same origin (/api is proxied), so the real height is readable: the preview ends
            // exactly where the paper does, whatever its number of sheets.
            const root = event.currentTarget.contentDocument?.documentElement;
            setLoaded({ src, height: root?.scrollHeight ?? pages * SHEET_HEIGHT_MM * PX_PER_MM });
          }}
          className="absolute top-0 left-1/2 origin-top border-0 bg-white"
          style={{
            width: `${SHEET_WIDTH_MM}mm`,
            height: `${documentHeight}px`,
            transform: `translateX(-50%) scale(${scale})`,
          }}
        />
      )}
      {loading && (
        <div className="absolute inset-0 bg-background p-4">
          <Skeleton className="size-full" />
          <span className="sr-only">Componiendo la portada…</span>
        </div>
      )}
    </div>
  );
}
