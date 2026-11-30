"""In-memory test doubles for the application ports."""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any

from msf_timeline_news.application.on_this_day import Edition, Medium, MonthDay, OnThisDay, Paper
from msf_timeline_news.application.timeline import (
    CountryYearCount,
    Dimension,
    FacetValue,
    MonthCount,
    NewsCard,
    NewsCursor,
    NewsFilters,
    YearMonth,
)
from msf_timeline_news.domain.front_page import Story
from msf_timeline_news.domain.health import HealthStatus
from msf_timeline_news.domain.news import (
    Author,
    NewsArticle,
    NewsParseError,
    RelatedNews,
    RelatedNewsSource,
    Tag,
    TagKind,
)
from msf_timeline_news.domain.pages import PageFetchError, PageStatus, StoredPage
from msf_timeline_news.domain.search import normalize_for_search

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


@dataclass
class InMemoryNewsQueries:
    """NewsQueries over in-memory cards, following the filter semantics of the port."""

    cards_: list[NewsCard] = field(default_factory=list)
    # Editor-picked related URLs of each news URL.
    links: dict[str, list[str]] = field(default_factory=dict)

    async def cards(
        self, filters: NewsFilters, *, after: NewsCursor | None, limit: int
    ) -> list[NewsCard]:
        matching = sorted(self._matching(filters), key=_card_key, reverse=True)
        if after is not None:
            matching = [c for c in matching if _card_key(c) < (after.published_at, after.slug)]
        return matching[:limit]

    async def cards_by_url(self, urls: Iterable[str]) -> list[NewsCard]:
        wanted = set(urls)
        return [card for card in self.cards_ if card.url in wanted]

    async def linking_to(self, url: str) -> list[str]:
        return [source for source, targets in self.links.items() if url in targets]

    async def published_range(self) -> tuple[YearMonth, YearMonth] | None:
        if not self.cards_:
            return None
        dates = [card.published_at for card in self.cards_]
        return YearMonth.of(min(dates)), YearMonth.of(max(dates))

    async def monthly_counts(self, filters: NewsFilters) -> list[MonthCount]:
        counts = Counter(YearMonth.of(card.published_at) for card in self._matching(filters))
        return [MonthCount(month, count) for month, count in counts.items()]

    async def facet_counts(self, dimension: Dimension, filters: NewsFilters) -> list[FacetValue]:
        counts: Counter[tuple[str, str, TagKind | None]] = Counter()
        for card in self._matching(filters):
            match dimension:
                case Dimension.COUNTRY:
                    counts.update((name, name, None) for name in card.countries)
                case Dimension.CONTEXT:
                    counts.update((name, name, None) for name in card.contexts)
                case Dimension.TAG:
                    counts.update((t.slug, t.name, t.kind) for t in card.tags)
        return [
            FacetValue(value=value, label=label, count=count, kind=kind)
            for (value, label, kind), count in sorted(counts.items(), key=lambda i: (-i[1], i[0]))
        ]

    async def country_year_counts(self, filters: NewsFilters) -> list[CountryYearCount]:
        counts = Counter(
            (country, YearMonth.of(card.published_at).year)
            for card in self._matching(filters)
            for country in card.countries
        )
        return [CountryYearCount(c, y, n) for (c, y), n in sorted(counts.items())]

    def _matching(self, filters: NewsFilters) -> list[NewsCard]:
        return [card for card in self.cards_ if _matches(card, filters)]


def _card_key(card: NewsCard) -> tuple[datetime, str]:
    return card.published_at, card.slug


def _matches(card: NewsCard, filters: NewsFilters) -> bool:
    text = normalize_for_search(
        " ".join([card.title, card.summary or "", *(t.name for t in card.tags)])
    )
    since, before = filters.published_since, filters.published_before
    return (
        (not filters.countries or bool(filters.countries & set(card.countries)))
        and (not filters.contexts or bool(filters.contexts & set(card.contexts)))
        and (not filters.tags or bool(filters.tags & {t.slug for t in card.tags}))
        and all(term in text for term in filters.search_terms)
        and (since is None or card.published_at >= since)
        and (before is None or card.published_at < before)
        and (filters.is_blog is None or filters.is_blog == card.is_blog_post)
    )


def make_card(slug: str, published_at: datetime, **overrides: Any) -> NewsCard:
    values: dict[str, Any] = {
        "slug": slug,
        "url": f"https://www.msf.es/noticia/{slug}",
        "title": f"Titular {slug}",
        "published_at": published_at,
        "summary": None,
        "image_url": None,
        "is_blog_post": False,
        "countries": (),
        "contexts": (),
        "tags": (),
    }
    return NewsCard(**(values | overrides))


def make_story(slug: str, year: int, *, month: int = 11, day: int = 20, **overrides: Any) -> Story:
    values: dict[str, Any] = {
        "url": f"https://www.msf.es/noticia/{slug}",
        "title": f"Titular {slug}",
        "subtitle": None,
        "summary": None,
        "published_at": datetime(year, month, day, 12, tzinfo=UTC),
        "image_url": None,
        "countries": (),
        "contexts": (),
        "related_count": 0,
    }
    return Story(**(values | overrides))


@dataclass
class InMemoryOnThisDayQueries:
    stories: list[Story] = field(default_factory=list)

    async def stories_on(self, day: MonthDay, *, up_to_year: int) -> list[Story]:
        return [
            story
            for story in self.stories
            if MonthDay.of(story.published_at) == day and story.year <= up_to_year
        ]

    async def story_counts(
        self, days: Sequence[MonthDay], *, up_to_year: int
    ) -> dict[MonthDay, int]:
        counts = Counter(
            MonthDay.of(story.published_at) for story in self.stories if story.year <= up_to_year
        )
        return {day: counts[day] for day in days if counts[day]}

    async def first_year(self) -> int | None:
        return min((story.year for story in self.stories), default=None)


class StubFrontPageRenderer:
    def render(self, edition: Edition, *, paper: Paper, medium: Medium = Medium.WEB) -> str:
        return f"<html>{edition.date} {paper} {medium} {edition.total}</html>"


def make_on_this_day(stories: Iterable[Story] = (), now: datetime = FIXED_NOW) -> OnThisDay:
    return OnThisDay.build(
        queries=InMemoryOnThisDayQueries(list(stories)),
        renderer=StubFrontPageRenderer(),
        clock=FixedClock(now),
    )
