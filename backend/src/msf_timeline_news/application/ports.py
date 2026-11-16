"""Output ports: what the application needs from the outside world."""

from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Protocol

from msf_timeline_news.domain.health import HealthStatus
from msf_timeline_news.domain.news import NewsArticle
from msf_timeline_news.domain.pages import PageStatus, StoredPage


class Clock(Protocol):
    def now(self) -> datetime: ...


class HealthCheck(Protocol):
    """A dependency (database, external API, queue...) that can report its health."""

    @property
    def name(self) -> str: ...

    async def check(self) -> HealthStatus: ...


class NewsPageParser(Protocol):
    """Turns the HTML of a news page into a NewsArticle.

    Raises NewsParseError when the page lacks the required data (title, publication date).
    """

    def parse(self, *, url: str, html: str) -> NewsArticle: ...


class NewsUrlSource(Protocol):
    """Lists the URLs of every news page the source publishes."""

    async def news_urls(self) -> list[str]: ...


class PageFetcher(Protocol):
    """Downloads the rendered HTML of a page. Raises PageFetchError when it gives up."""

    async def fetch(self, url: str) -> str: ...


class PageArchive(Protocol):
    """Pages already downloaded outside the pipeline (e.g. a directory of HTML files)."""

    def urls(self) -> list[str]: ...

    def read(self, url: str) -> str:
        """The stored HTML of one of ``urls()``."""
        ...


class PageStore(Protocol):
    """Persists source pages and their ingestion state, so every step can be resumed."""

    async def add_pending(self, urls: Iterable[str]) -> int:
        """Registers new URLs as pending, ignoring known ones. Returns how many were new."""
        ...

    async def urls_to_fetch(self, *, limit: int | None, max_attempts: int | None) -> list[str]:
        """Pages without HTML: pending first, then failed downloads with fewer than
        ``max_attempts`` (every failed download when it is None)."""
        ...

    async def save_html(self, url: str, *, html: str, fetched_at: datetime) -> None: ...

    async def mark_fetch_failed(self, url: str, *, error: str) -> None: ...

    async def pages_to_parse(
        self, *, include_parsed: bool, after_url: str | None, limit: int
    ) -> list[StoredPage]:
        """Pages with stored HTML, ordered by URL and starting after ``after_url``."""
        ...

    async def mark_parsed(self, url: str, *, parsed_at: datetime) -> None: ...

    async def mark_parse_failed(self, url: str, *, error: str) -> None: ...

    async def count_by_status(self) -> Mapping[PageStatus, int]: ...


class NewsRepository(Protocol):
    async def upsert(self, article: NewsArticle) -> None:
        """Inserts the article or replaces the stored one with the same URL."""
        ...

    async def get_by_url(self, url: str) -> NewsArticle | None: ...
