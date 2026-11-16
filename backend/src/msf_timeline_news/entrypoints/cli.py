"""Command-line input adapter for the ingestion pipeline (``msf-ingest``)."""

import argparse
import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from pathlib import Path

import structlog

from msf_timeline_news.application.ingestion import (
    DiscoverNewsPages,
    FetchPages,
    GetIngestionStats,
    ImportPages,
    PageOutcome,
    ParsePages,
)

log = structlog.get_logger()


@dataclass(frozen=True, slots=True)
class IngestionCommands:
    stats: GetIngestionStats
    parse: ParsePages
    # Builds the import of the pages saved in a directory.
    import_pages: Callable[[Path], ImportPages]
    # None when the Browser Run credentials are not configured.
    discover: DiscoverNewsPages | None
    fetch: FetchPages | None


CommandsFactory = Callable[[], AbstractAsyncContextManager[IngestionCommands]]

_MISSING_CREDENTIALS = "CF_ACCOUNT_ID and CF_API_TOKEN must be set to download from msf.es"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="msf-ingest", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("discover", help="register every news URL of the sitemap as pending")
    fetch = commands.add_parser("fetch", help="download pending pages (resumable)")
    fetch.add_argument("--limit", type=_positive_int, help="maximum pages to download")
    import_ = commands.add_parser(
        "import", help="load pages already saved as <directory>/<slug>.html (resumable)"
    )
    import_.add_argument("directory", type=_directory)
    parse = commands.add_parser("parse", help="extract news from the downloaded HTML")
    parse.add_argument(
        "--reparse", action="store_true", help="also re-parse pages that were already parsed"
    )
    commands.add_parser("stats", help="count pages per ingestion status")
    return parser


def main(argv: list[str] | None, commands_factory: CommandsFactory) -> int:
    args = build_parser().parse_args(argv)
    try:
        return asyncio.run(_run(args, commands_factory))
    except KeyboardInterrupt:
        log.warning("interrupted; progress is saved, run the same command again to resume")
        return 130


async def _run(args: argparse.Namespace, commands_factory: CommandsFactory) -> int:
    async with commands_factory() as commands:
        match args.command:
            case "discover":
                if commands.discover is None:
                    log.error(_MISSING_CREDENTIALS)
                    return 2
                result = await commands.discover.execute()
                log.info("discovered", found=result.found, added=result.added)
            case "fetch":
                if commands.fetch is None:
                    log.error(_MISSING_CREDENTIALS)
                    return 2
                await _report("fetch", commands.fetch.run(limit=args.limit))
            case "import":
                await _report("import", commands.import_pages(args.directory).run())
            case "parse":
                await _report("parse", commands.parse.run(reparse=args.reparse))
            case "stats":
                counts = await commands.stats.execute()
                log.info("stats", **{str(status): count for status, count in counts.items()})
    return 0


async def _report(step: str, outcomes: AsyncIterator[PageOutcome]) -> None:
    ok = failed = 0
    async for outcome in outcomes:
        if outcome.ok:
            ok += 1
            log.info(step, url=outcome.url, done=ok + failed)
        else:
            failed += 1
            log.warning(f"{step} failed", url=outcome.url, error=outcome.error)
    log.info(f"{step} finished", ok=ok, failed=failed)


def _directory(value: str) -> Path:
    path = Path(value)
    if not path.is_dir():
        raise argparse.ArgumentTypeError(f"{value} is not a directory")
    return path


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number
