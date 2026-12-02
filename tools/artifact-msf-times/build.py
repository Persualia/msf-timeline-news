"""Builds the "MSF Times" tab of the prototype artifact from the backend's own renderer.

Every edition of YEAR is rendered by the real use case (GetEdition + JinjaFrontPageRenderer) from
the database of APP_DATABASE_URL (read only), in sepia and white paper, and stored in a few JSON
files that the tab loads on demand; fonts, stylesheet and paper texture are shared files, linked
by every edition. Nothing of the front page is reimplemented in JavaScript.

Usage (from the repository root; APP_DATABASE_URL from .env, or the compose Postgres on :5433):

    uv --directory backend run --env-file ../.env python ../tools/artifact-msf-times/build.py \\
        <saved artifact index.html> <out_dir>

Options: --local-copy PATH / --no-local-copy (see update_local_copy).

Writes <out_dir>/index.html (the page without the platform's document skeleton) and the
supporting files at their published paths: msf-times/assets/* and msf-times/editions/MM.json
(one per month: every day of it, in both papers).
"""

import argparse
import asyncio
import json
import re
import shutil
from datetime import date, timedelta
from pathlib import Path

from msf_timeline_news.application.on_this_day import Edition, GetEdition, Paper
from msf_timeline_news.config import get_settings
from msf_timeline_news.infrastructure.clock import SystemClock
from msf_timeline_news.infrastructure.paper.renderer import (
    JinjaFrontPageRenderer,
    day_and_month,
)
from msf_timeline_news.infrastructure.persistence.engine import create_engine
from msf_timeline_news.infrastructure.persistence.news_queries import (
    SqlAlchemyOnThisDayQueries,
)
from sqlalchemy.engine import make_url

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# The frontend's public directory: the prototype is the site root (/, git-ignored there).
LOCAL_COPY = ROOT / "frontend/public"
# What the platform wraps around a published page, for the local copy.
SKELETON = (
    '<!doctype html><html lang="es"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
    "<style>:root{color-scheme:light;box-sizing:border-box}"
    "body{margin:0;padding:0;font:14px -apple-system,sans-serif;background:#fff;color:#000}"
    "img{max-width:100%}[hidden]:not([hidden=until-found i]){display:none!important}</style>"
    "</head><body>\n"
)
YEAR = 2026
# A day that YEAR lacks is printed from the last year that has it, so its news are not lost.
LEAP_DAY = date(2024, 2, 29)
# Published paths, relative to the page.
ASSETS = "msf-times/assets/"
EDITIONS = "msf-times/editions/"
# What the build owns in the local copy; everything else there (favicons...) is left alone.
INDEX = "index.html"
SUPPORT_DIR = "msf-times"
# A local server on PostgreSQL's default port is the Homebrew one, never this project's database.
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
DEFAULT_PORT = 5432

SECTION = """<section data-view="msf-times">
  <p class="try"><b>Prueba:</b> cambia de fecha · pasa al día siguiente · mira el {busiest}, el {empty} y el 29 de febrero (la edición de 2024) · cambia el papel · abre el HTML o descarga el PDF.</p>
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&display=swap">
  <div class="mt" id="p-times"></div>
</section>"""
# Where the tab's CSS and JS start: the current comment first, then the ones older saved copies
# of the artifact may still carry (tabs used to be lettered; the first engine had its own header).
_JS_STARTS = (
    "/* ---------- MSF Times ---------- */",
    "/* ---------- H · MSF Times ---------- */",
    "/* MSF Times engine for the prototype artifact",
)
_JS_END = "/* ---------- pestañas ---------- */"
_CSS_STARTS = (
    "/* MSF Times */",
    "/* H · MSF Times */",
    "/* H · MSF Times (constructor de «Tal día como hoy») */",
)
_CSS_END = "@media (prefers-reduced-motion:reduce)"
# The tab is the default view (no ``hidden``); it is replaced up to its own closing tag, so its
# position among the sections of <main> does not matter.
_SECTION_START = '<section data-view="msf-times">'
_SECTION_END = "</section>"
# The engine loaded the newspaper fonts from Google; the editions now bring their own.
_OLD_FONTS = re.compile(
    r'<link rel="stylesheet" href="https://fonts\.googleapis\.com/css2\?family=Manufacturing\+Consent[^"]*">\n'
)


def edition_days() -> list[date]:
    days = [date(YEAR, 1, 1) + timedelta(n) for n in range(366)]
    days = [day for day in days if day.year == YEAR]
    if not any(day.month == 2 and day.day == 29 for day in days):
        days.insert(days.index(date(YEAR, 3, 1)), LEAP_DAY)
    return days


def check_database(url: str) -> None:
    """Refuses a local server on 5432 (or a socket): that one is not this project's database."""
    parsed = make_url(url)
    host = parsed.host or ""
    local = not host or host.startswith("/") or host in LOCAL_HOSTS
    if local and (parsed.port or DEFAULT_PORT) == DEFAULT_PORT:
        raise SystemExit(
            f"refusing a local database on port {DEFAULT_PORT}: {parsed.render_as_string()}"
        )


async def render_editions(out_dir: Path) -> list[Edition]:
    settings = get_settings()
    check_database(settings.database_url)
    # Every transaction is READ ONLY: the build reads the archive, it never writes to it.
    engine = create_engine(settings.database_url)
    renderer = JinjaFrontPageRenderer(assets_url=ASSETS)
    get_edition = GetEdition(
        queries=SqlAlchemyOnThisDayQueries(
            engine.execution_options(postgresql_readonly=True)
        ),
        clock=SystemClock(),
    )
    try:
        editions = [await get_edition.execute(day) for day in edition_days()]
    finally:
        await engine.dispose()

    for path, content in renderer.asset_files().items():
        target = out_dir / ASSETS / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    (out_dir / EDITIONS).mkdir(parents=True, exist_ok=True)
    for month in range(1, 13):
        batch = {
            f"{e.date.month:02d}-{e.date.day:02d}": edition_entry(e, renderer)
            for e in editions
            if e.date.month == month
        }
        (out_dir / EDITIONS / f"{month:02d}.json").write_text(
            json.dumps(batch, ensure_ascii=False, separators=(",", ":")), "utf-8"
        )
    return editions


def edition_entry(
    edition: Edition, renderer: JinjaFrontPageRenderer
) -> dict[str, object]:
    """The edition in both papers. They only differ before ``<body>`` (in the class of the
    document), so the body is stored once: head of the paper + body is the whole document."""
    documents = {
        paper: compact(renderer.render(edition, paper=paper)) for paper in Paper
    }
    heads, bodies = {}, set()
    for paper, html in documents.items():
        cut = html.index("<body>")
        heads[str(paper)] = html[:cut]
        bodies.add(html[cut:])
    if len(bodies) != 1:
        raise SystemExit(f"papers differ beyond the head on {edition.date}")
    counts = edition.year_counts
    return {
        "date": edition.date.isoformat(),
        "total": edition.total,
        # First year, last year and how many distinct years: the summary of /api/on-this-day.
        "years": [counts[0].year, counts[-1].year, len(counts)] if counts else [],
        "pages": edition.front_page.page_count,
        # In reading order, as [year, title, url, place or null] to keep the file small.
        "stories": [
            [story.year, story.title, story.url, story.place]
            for story in (placed.story for placed in edition.front_page.stories)
        ],
        "head": heads,
        "body": bodies.pop(),
    }


def compact(html: str) -> str:
    """Drops the indentation of the template: the browser ignores it, the artifact pays for it."""
    return re.sub(r"\n\s+", "\n", html)


def replace_between(page: str, start: str, end: str, new: str) -> str:
    if page.count(start) != 1 or page.count(end) != 1:
        raise SystemExit(f"markers not found once: {start[:50]!r} / {end[:50]!r}")
    head, rest = page.split(start)
    _, tail = rest.split(end)
    return head + new + end + tail


def first_marker(page: str, candidates: tuple[str, ...]) -> str:
    for marker in candidates:
        if marker in page:
            return marker
    raise SystemExit(f"none of the markers found: {candidates!r}")


def replace_section(page: str, new: str) -> str:
    """Replaces the MSF Times section, from its opening tag to the first ``</section>`` after it
    (the section holds no nested one), wherever it sits in <main>."""
    if page.count(_SECTION_START) != 1:
        raise SystemExit(f"marker not found once: {_SECTION_START!r}")
    start = page.index(_SECTION_START)
    end = page.index(_SECTION_END, start) + len(_SECTION_END)
    return page[:start] + new + page[end:]


def build_page(source: Path, out_dir: Path, editions: list[Edition]) -> None:
    page = source.read_text("utf-8")
    if "<title>" in page and page.rstrip().endswith("</body></html>"):
        # Drop the skeleton the platform wraps around the published page.
        page = (
            page[page.index("<title>") : page.rindex("</body></html>")].rstrip() + "\n"
        )
    if 'data-view="msf-times"' not in page:
        raise SystemExit("the page has no MSF Times tab to replace")

    # The first of the busiest days, and the days without news.
    busiest = max(editions, key=lambda e: (e.total, -e.date.toordinal()))
    empty = [e for e in editions if e.total == 0]

    page = _OLD_FONTS.sub("", page)
    page = replace_between(
        page,
        first_marker(page, _CSS_STARTS),
        _CSS_END,
        (HERE / "tab.css").read_text("utf-8") + "\n",
    )
    page = replace_between(
        page,
        first_marker(page, _JS_STARTS),
        _JS_END,
        (HERE / "tab.js").read_text("utf-8") + "\n",
    )
    page = replace_section(
        page,
        SECTION.format(
            busiest=(
                f"{day_and_month(busiest.date)} ({busiest.total} noticias, "
                f"{busiest.front_page.page_count} páginas)"
            ),
            empty=f"{day_and_month(empty[0].date)} (ninguna)"
            if empty
            else "29 de febrero",
        ),
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / INDEX).write_text(page, "utf-8")


def update_local_copy(out_dir: Path, local: Path) -> None:
    """Replaces the copy the frontend serves at / with the output: index.html, a whole document
    with a minimal skeleton of its own, and msf-times/ (nothing of earlier builds is left there).
    Only those two entries are touched, so the copy can live next to other public files."""
    index = local / INDEX
    ours = index.exists() and 'data-view="msf-times"' in index.read_text("utf-8")
    if not ours and (index.exists() or (local / SUPPORT_DIR).exists()):
        raise SystemExit(
            f"{index} is not a copy of the prototype; not touching {local}"
        )
    local.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(local / SUPPORT_DIR, ignore_errors=True)
    shutil.copytree(out_dir / SUPPORT_DIR, local / SUPPORT_DIR)
    page = (out_dir / INDEX).read_text("utf-8")
    index.write_text(SKELETON + page + "</body></html>\n", "utf-8")
    print(f"local copy updated: {index} and {local / SUPPORT_DIR}/")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0] if __doc__ else None
    )
    parser.add_argument(
        "source", type=Path, help="saved copy of the published index.html"
    )
    parser.add_argument(
        "out_dir", type=Path, help="where to write the files to publish"
    )
    parser.add_argument(
        "--local-copy",
        type=Path,
        default=LOCAL_COPY,
        help=f"directory served at the site root (default: {LOCAL_COPY.relative_to(ROOT)})",
    )
    parser.add_argument(
        "--no-local-copy", action="store_true", help="leave the local copy alone"
    )
    args = parser.parse_args()

    editions = asyncio.run(render_editions(args.out_dir))
    build_page(args.source, args.out_dir, editions)
    files = sorted(p for p in args.out_dir.rglob("*") if p.is_file())
    for path in files:
        print(
            f"{path.stat().st_size / 1024:10.0f} KB  {path.relative_to(args.out_dir)}"
        )
    total = sum(p.stat().st_size for p in files)
    print(f"{total / 1024 / 1024:10.1f} MB  in {len(files)} files")
    if not args.no_local_copy:
        update_local_copy(args.out_dir, args.local_copy)


if __name__ == "__main__":
    main()
