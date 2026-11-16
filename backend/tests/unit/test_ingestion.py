from collections.abc import AsyncIterator

import pytest

from msf_timeline_news.application.ingestion import (
    DiscoverNewsPages,
    FetchPages,
    GetIngestionStats,
    ImportPages,
    PageOutcome,
    ParsePages,
)
from msf_timeline_news.domain.pages import PageStatus
from tests.fakes import (
    FIXED_NOW,
    FixedClock,
    InMemoryNewsRepository,
    InMemoryPageArchive,
    InMemoryPageStore,
    StubFetcher,
    StubParser,
    StubUrlSource,
)

A, B, C = (f"https://www.msf.es/noticia/{slug}" for slug in "abc")


@pytest.fixture
def store() -> InMemoryPageStore:
    return InMemoryPageStore()


@pytest.fixture
def news() -> InMemoryNewsRepository:
    return InMemoryNewsRepository()


def fetch_pages(
    store: InMemoryPageStore, fetcher: StubFetcher, max_attempts: int = 3
) -> FetchPages:
    return FetchPages(fetcher=fetcher, store=store, clock=FixedClock(), max_attempts=max_attempts)


def parse_pages(store: InMemoryPageStore, news: InMemoryNewsRepository) -> ParsePages:
    return ParsePages(parser=StubParser(), store=store, news=news, clock=FixedClock(), batch_size=2)


async def collect(outcomes: AsyncIterator[PageOutcome]) -> list[PageOutcome]:
    return [outcome async for outcome in outcomes]


# --- discover ---------------------------------------------------------------


async def test_discover_registers_urls_as_pending(store: InMemoryPageStore) -> None:
    use_case = DiscoverNewsPages(source=StubUrlSource([A, B, A]), store=store)

    result = await use_case.execute()

    assert (result.found, result.added) == (2, 2)
    assert {url: row.status for url, row in store.rows.items()} == {
        A: PageStatus.PENDING,
        B: PageStatus.PENDING,
    }


async def test_discover_is_idempotent_and_keeps_existing_state(store: InMemoryPageStore) -> None:
    await store.add_pending([A])
    await store.save_html(A, html="<html/>", fetched_at=FIXED_NOW)

    result = await DiscoverNewsPages(source=StubUrlSource([A, B]), store=store).execute()

    assert (result.found, result.added) == (2, 1)
    assert store.rows[A].status is PageStatus.FETCHED


# --- fetch ------------------------------------------------------------------


async def test_fetch_stores_html_and_reports_each_page(store: InMemoryPageStore) -> None:
    await store.add_pending([A, B])
    fetcher = StubFetcher(pages={A: "<a/>", B: "<b/>"})

    outcomes = await collect(fetch_pages(store, fetcher).run())

    assert outcomes == [PageOutcome(A), PageOutcome(B)]
    assert store.rows[A].html == "<a/>"
    assert store.rows[A].status is PageStatus.FETCHED
    assert store.rows[A].fetched_at == FIXED_NOW
    assert store.rows[A].attempts == 1


async def test_fetch_respects_the_limit(store: InMemoryPageStore) -> None:
    await store.add_pending([A, B, C])
    fetcher = StubFetcher()

    await collect(fetch_pages(store, fetcher).run(limit=2))

    assert fetcher.requested == [A, B]
    assert store.rows[C].status is PageStatus.PENDING


async def test_fetch_marks_failures_and_continues(store: InMemoryPageStore) -> None:
    await store.add_pending([A, B])

    outcomes = await collect(fetch_pages(store, StubFetcher(failing={A})).run())

    assert outcomes == [PageOutcome(A, error=f"{A}: boom"), PageOutcome(B)]
    assert store.rows[A].status is PageStatus.ERROR
    assert store.rows[A].attempts == 1
    assert store.rows[B].status is PageStatus.FETCHED


async def test_fetch_resumes_skipping_downloaded_pages(store: InMemoryPageStore) -> None:
    await store.add_pending([A, B])
    await collect(fetch_pages(store, StubFetcher()).run(limit=1))
    fetcher = StubFetcher()

    await collect(fetch_pages(store, fetcher).run())

    assert fetcher.requested == [B]


async def test_fetch_retries_failed_pages_until_max_attempts(store: InMemoryPageStore) -> None:
    await store.add_pending([A])
    fetcher = StubFetcher(failing={A})

    for _ in range(3):
        await collect(fetch_pages(store, fetcher, max_attempts=2).run())

    assert fetcher.requested == [A, A]
    assert store.rows[A].attempts == 2


# --- import -----------------------------------------------------------------


def import_pages(store: InMemoryPageStore, pages: dict[str, str]) -> ImportPages:
    return ImportPages(archive=InMemoryPageArchive(pages), store=store, clock=FixedClock())


async def test_import_stores_archived_html_registering_unknown_urls(
    store: InMemoryPageStore,
) -> None:
    await store.add_pending([A, C])

    outcomes = await collect(import_pages(store, {A: "<a>", B: "<b>"}).run())

    assert [outcome.url for outcome in outcomes] == [A, B]
    assert (store.rows[A].status, store.rows[A].html) == (PageStatus.FETCHED, "<a>")
    assert (store.rows[B].html, store.rows[B].fetched_at) == ("<b>", FIXED_NOW)
    assert store.rows[C].status is PageStatus.PENDING


async def test_import_is_resumable_and_keeps_processed_pages(
    store: InMemoryPageStore, news: InMemoryNewsRepository
) -> None:
    await collect(import_pages(store, {A: "<a>", B: "broken"}).run())
    await collect(parse_pages(store, news).run())

    outcomes = await collect(import_pages(store, {A: "<a2>", B: "broken", C: "<c>"}).run())

    assert [outcome.url for outcome in outcomes] == [C]
    assert (store.rows[A].status, store.rows[A].html) == (PageStatus.PARSED, "<a>")
    # A page that failed to parse keeps its HTML and its error.
    assert store.rows[B].status is PageStatus.ERROR


async def test_import_recovers_pages_whose_downloads_were_exhausted(
    store: InMemoryPageStore,
) -> None:
    await store.add_pending([A])
    for _ in range(5):
        await store.mark_fetch_failed(A, error="boom")

    await collect(import_pages(store, {A: "<a>"}).run())

    assert (store.rows[A].status, store.rows[A].error) == (PageStatus.FETCHED, None)


# --- parse ------------------------------------------------------------------


async def test_parse_saves_news_and_marks_pages_parsed(
    store: InMemoryPageStore, news: InMemoryNewsRepository
) -> None:
    await store.add_pending([A, B, C])
    for url in (A, B, C):  # three pages with batch_size=2 exercises the pagination
        await store.save_html(url, html=f"<{url}>", fetched_at=FIXED_NOW)

    outcomes = await collect(parse_pages(store, news).run())

    assert outcomes == [PageOutcome(A), PageOutcome(B), PageOutcome(C)]
    assert set(news.articles) == {A, B, C}
    assert all(store.rows[url].status is PageStatus.PARSED for url in (A, B, C))
    assert store.rows[A].parsed_at == FIXED_NOW


async def test_parse_marks_unparseable_pages_as_error_keeping_the_html(
    store: InMemoryPageStore, news: InMemoryNewsRepository
) -> None:
    await store.add_pending([A])
    await store.save_html(A, html="broken", fetched_at=FIXED_NOW)

    outcomes = await collect(parse_pages(store, news).run())

    assert outcomes == [PageOutcome(A, error=f"{A}: unparseable")]
    assert store.rows[A].status is PageStatus.ERROR
    assert store.rows[A].html == "broken"
    assert news.articles == {}


async def test_parse_skips_already_parsed_pages_unless_reparsing(
    store: InMemoryPageStore, news: InMemoryNewsRepository
) -> None:
    await store.add_pending([A])
    await store.save_html(A, html="v1", fetched_at=FIXED_NOW)
    await collect(parse_pages(store, news).run())
    store.rows[A].html = "v2"

    assert await collect(parse_pages(store, news).run()) == []
    assert await collect(parse_pages(store, news).run(reparse=True)) == [PageOutcome(A)]
    assert news.articles[A].title == "v2"


async def test_failed_downloads_are_not_parsed(
    store: InMemoryPageStore, news: InMemoryNewsRepository
) -> None:
    await store.add_pending([A])
    await store.mark_fetch_failed(A, error="boom")

    assert await collect(parse_pages(store, news).run(reparse=True)) == []


# --- stats ------------------------------------------------------------------


async def test_stats_report_every_status(store: InMemoryPageStore) -> None:
    await store.add_pending([A, B])
    await store.save_html(A, html="<a/>", fetched_at=FIXED_NOW)

    counts = await GetIngestionStats(store=store).execute()

    assert counts == {
        PageStatus.PENDING: 1,
        PageStatus.FETCHED: 1,
        PageStatus.PARSED: 0,
        PageStatus.ERROR: 0,
    }
