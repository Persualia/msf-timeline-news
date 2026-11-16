"""In-memory test doubles for the application ports."""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any

from msf_timeline_news.domain.health import HealthStatus
from msf_timeline_news.domain.news import (
    Author,
    NewsArticle,
    NewsParseError,
    RelatedNews,
    RelatedNewsSource,
    Tag,
)
from msf_timeline_news.domain.pages import PageFetchError, PageStatus, StoredPage

FIXED_NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


@dataclass
class FixedClock:
    instant: datetime = FIXED_NOW

    def now(self) -> datetime:
        return self.instant


@dataclass
class StubHealthCheck:
    name: str
    status: HealthStatus = HealthStatus.OK

    async def check(self) -> HealthStatus:
        return self.status


_ARTICLE = NewsArticle(
    url="https://www.msf.es/noticia/a",
    title="Titular",
    subtitle="Subtítulo.",
    published_at=datetime(2020, 5, 1, 9, 30, tzinfo=UTC),
    summary="Resumen.",
    image_url="https://www.msf.es/img.jpg",
    authors=(Author(name="MSF", url="https://www.msf.es/autor/msf"),),
    tags=(Tag(name="Sudán", url="https://www.msf.es/tema/sudan"),),
    countries=("Sudán",),
    contexts=("Epidemia",),
    medical_activities=(),
    related_news=(
        RelatedNews(url="https://www.msf.es/noticia/b", source=RelatedNewsSource.MANUAL),
    ),
)


def make_article(url: str = _ARTICLE.url, **overrides: Any) -> NewsArticle:
    return replace(_ARTICLE, url=url, **overrides)


@dataclass
class StubUrlSource:
    urls: list[str]

    async def news_urls(self) -> list[str]:
        return list(self.urls)


@dataclass
class InMemoryPageArchive:
    pages: dict[str, str]

    def urls(self) -> list[str]:
        return list(self.pages)

    def read(self, url: str) -> str:
        return self.pages[url]


@dataclass
class StubFetcher:
    """Returns ``pages[url]``; URLs listed in ``failing`` raise PageFetchError."""

    pages: dict[str, str] = field(default_factory=dict)
    failing: set[str] = field(default_factory=set)
    requested: list[str] = field(default_factory=list)

    async def fetch(self, url: str) -> str:
        self.requested.append(url)
        if url in self.failing:
            raise PageFetchError(f"{url}: boom")
        return self.pages.get(url, f"<html>{url}</html>")


class StubParser:
    """Parses any HTML into an article for its URL, except HTML containing ``broken``."""

    def parse(self, *, url: str, html: str) -> NewsArticle:
        if "broken" in html:
            raise NewsParseError(f"{url}: unparseable")
        return make_article(url, title=html)


@dataclass
class _PageRow:
    status: PageStatus = PageStatus.PENDING
    html: str | None = None
    attempts: int = 0
    error: str | None = None
    fetched_at: datetime | None = None
    parsed_at: datetime | None = None


@dataclass
class InMemoryPageStore:
    rows: dict[str, _PageRow] = field(default_factory=dict)

    async def add_pending(self, urls: Iterable[str]) -> int:
        new = [url for url in dict.fromkeys(urls) if url not in self.rows]
        self.rows.update((url, _PageRow()) for url in new)
        return len(new)

    async def urls_to_fetch(self, *, limit: int | None, max_attempts: int | None) -> list[str]:
        candidates = sorted(
            (row.attempts, url)
            for url, row in self.rows.items()
            if row.status is PageStatus.PENDING
            or (
                row.status is PageStatus.ERROR
                and row.html is None
                and (max_attempts is None or row.attempts < max_attempts)
            )
        )
        return [url for _, url in candidates][:limit]

    async def save_html(self, url: str, *, html: str, fetched_at: datetime) -> None:
        row = self.rows[url]
        row.status, row.html, row.fetched_at, row.error = PageStatus.FETCHED, html, fetched_at, None
        row.attempts += 1

    async def mark_fetch_failed(self, url: str, *, error: str) -> None:
        row = self.rows[url]
        row.status, row.error = PageStatus.ERROR, error
        row.attempts += 1

    async def pages_to_parse(
        self, *, include_parsed: bool, after_url: str | None, limit: int
    ) -> list[StoredPage]:
        return [
            StoredPage(url, row.html)
            for url, row in sorted(self.rows.items())
            if row.html is not None
            and (include_parsed or row.status is PageStatus.FETCHED)
            and (after_url is None or url > after_url)
        ][:limit]

    async def mark_parsed(self, url: str, *, parsed_at: datetime) -> None:
        row = self.rows[url]
        row.status, row.parsed_at, row.error = PageStatus.PARSED, parsed_at, None

    async def mark_parse_failed(self, url: str, *, error: str) -> None:
        row = self.rows[url]
        row.status, row.error = PageStatus.ERROR, error

    async def count_by_status(self) -> Mapping[PageStatus, int]:
        return Counter(row.status for row in self.rows.values())


@dataclass
class InMemoryNewsRepository:
    articles: dict[str, NewsArticle] = field(default_factory=dict)

    async def upsert(self, article: NewsArticle) -> None:
        self.articles[article.url] = article

    async def get_by_url(self, url: str) -> NewsArticle | None:
        return self.articles.get(url)
