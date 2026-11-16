from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from msf_timeline_news.application.ingestion import (
    DiscoverNewsPages,
    FetchPages,
    GetIngestionStats,
    ImportPages,
    ParsePages,
)
from msf_timeline_news.domain.pages import PageStatus
from msf_timeline_news.entrypoints.cli import CommandsFactory, IngestionCommands, main
from msf_timeline_news.infrastructure.page_archive import DirectoryPageArchive
from tests.fakes import (
    FixedClock,
    InMemoryNewsRepository,
    InMemoryPageStore,
    StubFetcher,
    StubParser,
    StubUrlSource,
)

URLS = [f"https://www.msf.es/noticia/{n}" for n in range(3)]


def factory(store: InMemoryPageStore, *, with_credentials: bool = True) -> CommandsFactory:
    fetcher, clock = StubFetcher(), FixedClock()

    @asynccontextmanager
    async def commands() -> AsyncIterator[IngestionCommands]:
        yield IngestionCommands(
            stats=GetIngestionStats(store=store),
            parse=ParsePages(
                parser=StubParser(), store=store, news=InMemoryNewsRepository(), clock=clock
            ),
            import_pages=lambda directory: ImportPages(
                archive=DirectoryPageArchive(directory), store=store, clock=clock
            ),
            discover=DiscoverNewsPages(source=StubUrlSource(URLS), store=store)
            if with_credentials
            else None,
            fetch=FetchPages(fetcher=fetcher, store=store, clock=clock)
            if with_credentials
            else None,
        )

    return commands


def test_runs_the_whole_pipeline_step_by_step() -> None:
    store = InMemoryPageStore()

    assert main(["discover"], factory(store)) == 0
    assert main(["fetch", "--limit", "2"], factory(store)) == 0
    assert main(["parse"], factory(store)) == 0
    assert main(["stats"], factory(store)) == 0

    statuses = [row.status for row in store.rows.values()]
    assert statuses.count(PageStatus.PARSED) == 2
    assert statuses.count(PageStatus.PENDING) == 1


def test_imports_pages_saved_in_a_directory(tmp_path: Path) -> None:
    (tmp_path / "a.html").write_text("<a>", encoding="utf-8")
    (tmp_path / "b.html").write_text("broken", encoding="utf-8")
    (tmp_path / "_fallidas.txt").write_text("not a page", encoding="utf-8")
    store = InMemoryPageStore()

    assert main(["import", str(tmp_path)], factory(store)) == 0
    assert main(["parse"], factory(store)) == 0

    assert {url: row.status for url, row in store.rows.items()} == {
        "https://www.msf.es/noticia/a": PageStatus.PARSED,
        "https://www.msf.es/noticia/b": PageStatus.ERROR,
    }
    assert store.rows["https://www.msf.es/noticia/a"].html == "<a>"


def test_import_rejects_a_missing_directory(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        main(["import", str(tmp_path / "nope")], factory(InMemoryPageStore()))


@pytest.mark.parametrize("command", ["discover", "fetch"])
def test_download_commands_require_browser_run_credentials(command: str) -> None:
    assert main([command], factory(InMemoryPageStore(), with_credentials=False)) == 2


def test_rejects_a_non_positive_limit() -> None:
    with pytest.raises(SystemExit):
        main(["fetch", "--limit", "0"], factory(InMemoryPageStore()))
