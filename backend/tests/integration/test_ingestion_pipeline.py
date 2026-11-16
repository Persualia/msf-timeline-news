"""discover -> fetch -> parse against PostgreSQL, with the real parser and a stubbed download."""

from collections.abc import AsyncIterator
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine

from msf_timeline_news.application.ingestion import (
    DiscoverNewsPages,
    FetchPages,
    GetIngestionStats,
    PageOutcome,
    ParsePages,
)
from msf_timeline_news.domain.pages import PageStatus
from msf_timeline_news.infrastructure.msf_news_parser import ScraplingNewsPageParser
from msf_timeline_news.infrastructure.persistence.news_repository import PostgresNewsRepository
from msf_timeline_news.infrastructure.persistence.page_store import PostgresPageStore
from tests.fakes import FixedClock, StubFetcher, StubUrlSource

FIXTURE = Path(__file__).parents[1] / "unit" / "fixtures" / "msf_news_page.html"
GOOD = "https://www.msf.es/noticia/cisjordania-hebron"
NOT_NEWS = "https://www.msf.es/noticia/pagina-rota"
GONE = "https://www.msf.es/noticia/caida"


async def drain(outcomes: AsyncIterator[PageOutcome]) -> list[PageOutcome]:
    return [outcome async for outcome in outcomes]


async def test_pipeline_persists_parsed_news_and_tracks_failures(db: AsyncEngine) -> None:
    store, news, clock = PostgresPageStore(db), PostgresNewsRepository(db), FixedClock()
    fetcher = StubFetcher(
        pages={GOOD: FIXTURE.read_text(encoding="utf-8"), NOT_NEWS: "<html></html>"},
        failing={GONE},
    )

    await DiscoverNewsPages(source=StubUrlSource([GOOD, NOT_NEWS, GONE]), store=store).execute()
    await drain(FetchPages(fetcher=fetcher, store=store, clock=clock).run())
    parse = ParsePages(parser=ScraplingNewsPageParser(), store=store, news=news, clock=clock)
    outcomes = await drain(parse.run())

    assert [outcome.ok for outcome in outcomes] == [True, False]
    article = await news.get_by_url(GOOD)
    assert article is not None
    assert article.title.startswith("Cisjordania")
    assert await GetIngestionStats(store=store).execute() == {
        PageStatus.PENDING: 0,
        PageStatus.FETCHED: 0,
        PageStatus.PARSED: 1,
        PageStatus.ERROR: 2,
    }
    # Re-running is a no-op: nothing left to download (GONE awaits its retry) or to parse.
    assert await drain(parse.run()) == []
