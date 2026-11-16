"""Resumable ingestion pipeline: discover URLs -> fetch raw HTML -> parse into news.

Pages downloaded outside the pipeline can be imported instead of fetched.

Each step persists its progress page by page, so any of them can be interrupted and re-run.
"""

from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass

from msf_timeline_news.application.ports import (
    Clock,
    NewsPageParser,
    NewsRepository,
    NewsUrlSource,
    PageArchive,
    PageFetcher,
    PageStore,
)
from msf_timeline_news.domain.news import NewsParseError
from msf_timeline_news.domain.pages import PageFetchError, PageStatus


@dataclass(frozen=True, slots=True)
class DiscoveryResult:
    found: int
    added: int


@dataclass(frozen=True, slots=True)
class PageOutcome:
    url: str
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


class DiscoverNewsPages:
    def __init__(self, *, source: NewsUrlSource, store: PageStore) -> None:
        self._source = source
        self._store = store

    async def execute(self) -> DiscoveryResult:
        urls = await self._source.news_urls()
        added = await self._store.add_pending(urls)
        return DiscoveryResult(found=len(set(urls)), added=added)


class FetchPages:
    def __init__(
        self, *, fetcher: PageFetcher, store: PageStore, clock: Clock, max_attempts: int = 3
    ) -> None:
        self._fetcher = fetcher
        self._store = store
        self._clock = clock
        self._max_attempts = max_attempts

    async def run(self, *, limit: int | None = None) -> AsyncIterator[PageOutcome]:
        """Downloads up to ``limit`` pages, yielding as each one is stored or marked failed."""
        urls = await self._store.urls_to_fetch(limit=limit, max_attempts=self._max_attempts)
        for url in urls:
            try:
                html = await self._fetcher.fetch(url)
            except PageFetchError as exc:
                await self._store.mark_fetch_failed(url, error=str(exc))
                yield PageOutcome(url, error=str(exc))
                continue
            await self._store.save_html(url, html=html, fetched_at=self._clock.now())
            yield PageOutcome(url)


class ImportPages:
    def __init__(self, *, archive: PageArchive, store: PageStore, clock: Clock) -> None:
        self._archive = archive
        self._store = store
        self._clock = clock

    async def run(self) -> AsyncIterator[PageOutcome]:
        """Stores the archived HTML of every page that has none yet, registering new URLs.

        Pages that already have HTML are left alone, so re-running only imports what is new.
        """
        urls = self._archive.urls()
        await self._store.add_pending(urls)
        without_html = set(await self._store.urls_to_fetch(limit=None, max_attempts=None))
        for url in urls:
            if url not in without_html:
                continue
            await self._store.save_html(
                url, html=self._archive.read(url), fetched_at=self._clock.now()
            )
            yield PageOutcome(url)


class ParsePages:
    def __init__(
        self,
        *,
        parser: NewsPageParser,
        store: PageStore,
        news: NewsRepository,
        clock: Clock,
        batch_size: int = 100,
    ) -> None:
        self._parser = parser
        self._store = store
        self._news = news
        self._clock = clock
        self._batch_size = batch_size

    async def run(self, *, reparse: bool = False) -> AsyncIterator[PageOutcome]:
        """Parses fetched pages (or every stored page when ``reparse``) and upserts the news."""
        after_url: str | None = None
        while pages := await self._store.pages_to_parse(
            include_parsed=reparse, after_url=after_url, limit=self._batch_size
        ):
            for page in pages:
                try:
                    article = self._parser.parse(url=page.url, html=page.html)
                except NewsParseError as exc:
                    await self._store.mark_parse_failed(page.url, error=str(exc))
                    yield PageOutcome(page.url, error=str(exc))
                    continue
                # Upsert first: if the process dies in between, the page is simply re-parsed.
                await self._news.upsert(article)
                await self._store.mark_parsed(page.url, parsed_at=self._clock.now())
                yield PageOutcome(page.url)
            after_url = pages[-1].url


class GetIngestionStats:
    def __init__(self, *, store: PageStore) -> None:
        self._store = store

    async def execute(self) -> Mapping[PageStatus, int]:
        counts = await self._store.count_by_status()
        return {status: counts.get(status, 0) for status in PageStatus}
