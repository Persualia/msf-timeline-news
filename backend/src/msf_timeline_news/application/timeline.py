"""Read side of the timeline: filtered news cards, monthly histogram, facets and threads.

Filter semantics (the same for every query): values of one dimension are alternatives (OR),
dimensions combine with AND, and every word of the text must appear (AND), ignoring case and
accents. Facets are disjunctive: each one is counted without its own filter, so the user can
keep adding values of a dimension that is already filtered.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Protocol, Self

from msf_timeline_news.application.ports import NewsRepository
from msf_timeline_news.domain.news import (
    SITE_TIMEZONE,
    Author,
    RelatedNewsSource,
    TagKind,
    news_url,
)
from msf_timeline_news.domain.search import normalize_for_search

MAX_PAGE_SIZE = 100


class Dimension(StrEnum):
    COUNTRY = "country"
    CONTEXT = "context"
    TAG = "tag"


@dataclass(frozen=True, slots=True)
class NewsFilters:
    countries: frozenset[str] = frozenset()
    contexts: frozenset[str] = frozenset()
    # Tag slugs (see Tag.slug).
    tags: frozenset[str] = frozenset()
    text: str | None = None
    # Inclusive calendar dates in the site's timezone.
    published_from: date | None = None
    published_to: date | None = None
    # None: both; True: only "El blog solidario" posts; False: no blog posts.
    is_blog: bool | None = None

    def without(self, dimension: Dimension) -> Self:
        match dimension:
            case Dimension.COUNTRY:
                return replace(self, countries=frozenset())
            case Dimension.CONTEXT:
                return replace(self, contexts=frozenset())
            case Dimension.TAG:
                return replace(self, tags=frozenset())

    def selected(self, dimension: Dimension) -> frozenset[str]:
        return {
            Dimension.COUNTRY: self.countries,
            Dimension.CONTEXT: self.contexts,
            Dimension.TAG: self.tags,
        }[dimension]

    @property
    def search_terms(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(normalize_for_search(self.text or "").split()))

    @property
    def published_since(self) -> datetime | None:
        """First instant of ``published_from``."""
        return _start_of_day(self.published_from) if self.published_from else None

    @property
    def published_before(self) -> datetime | None:
        """First instant after ``published_to``."""
        return _start_of_day(self.published_to + timedelta(days=1)) if self.published_to else None


def _start_of_day(day: date) -> datetime:
    return datetime.combine(day, time(), tzinfo=SITE_TIMEZONE)


# --- Read models -------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, order=True)
class YearMonth:
    year: int
    month: int

    @classmethod
    def of(cls, value: date | datetime) -> Self:
        if isinstance(value, datetime):
            value = value.astimezone(SITE_TIMEZONE)
        return cls(value.year, value.month)

    def next(self) -> Self:
        return type(self)(self.year + self.month // 12, self.month % 12 + 1)

    def __str__(self) -> str:
        return f"{self.year:04d}-{self.month:02d}"


@dataclass(frozen=True, slots=True)
class TagRef:
    slug: str
    name: str
    kind: TagKind


@dataclass(frozen=True, slots=True)
class NewsCard:
    slug: str
    url: str
    title: str
    published_at: datetime
    # The page description, or the subtitle when the page has none.
    summary: str | None
    image_url: str | None
    is_blog_post: bool
    countries: tuple[str, ...]
    contexts: tuple[str, ...]
    tags: tuple[TagRef, ...]


@dataclass(frozen=True, slots=True)
class NewsCursor:
    """Keyset position: the last card of the previous page (newest first, then by slug)."""

    published_at: datetime
    slug: str


@dataclass(frozen=True, slots=True)
class NewsPage:
    items: tuple[NewsCard, ...]
    next_cursor: NewsCursor | None


@dataclass(frozen=True, slots=True)
class MonthCount:
    month: YearMonth
    count: int


@dataclass(frozen=True, slots=True)
class Histogram:
    """One bucket per month from ``first`` to ``last``, months without news included."""

    first: YearMonth
    last: YearMonth
    total: int
    buckets: tuple[MonthCount, ...]


@dataclass(frozen=True, slots=True)
class FacetValue:
    # Country or context name, or tag slug.
    value: str
    label: str
    count: int
    kind: TagKind | None = None


@dataclass(frozen=True, slots=True)
class Facets:
    countries: tuple[FacetValue, ...]
    contexts: tuple[FacetValue, ...]
    tags: tuple[FacetValue, ...]


@dataclass(frozen=True, slots=True)
class CountryYearCount:
    country: str
    year: int
    count: int


class ThreadRelation(StrEnum):
    # The article lists the other one among its related news.
    LINKS_TO = "links_to"
    # The other article lists this one.
    LINKED_FROM = "linked_from"
    BOTH = "both"


@dataclass(frozen=True, slots=True)
class ThreadItem:
    relation: ThreadRelation
    news: NewsCard


@dataclass(frozen=True, slots=True)
class NewsDetail:
    news: NewsCard
    subtitle: str | None
    authors: tuple[Author, ...]
    # Editor-picked related news in either direction, oldest first.
    thread: tuple[ThreadItem, ...]
    # Editor-picked links to pages that are not news in the timeline (videos, galleries...).
    external_links: tuple[str, ...]


# --- Port --------------------------------------------------------------------------------------


class NewsQueries(Protocol):
    """Read-only access to the stored news, applying ``NewsFilters`` as documented above."""

    async def cards(
        self, filters: NewsFilters, *, after: NewsCursor | None, limit: int
    ) -> list[NewsCard]:
        """Newest first (ties by slug, descending), strictly after ``after``."""
        ...

    async def cards_by_url(self, urls: Iterable[str]) -> list[NewsCard]:
        """The cards of the given URLs that are stored, in any order."""
        ...

    async def linking_to(self, url: str) -> list[str]:
        """URLs of the news whose editor-picked related news include ``url``."""
        ...

    async def published_range(self) -> tuple[YearMonth, YearMonth] | None:
        """First and last month with news, ignoring filters; None when there is no news."""
        ...

    async def monthly_counts(self, filters: NewsFilters) -> list[MonthCount]:
        """Months with at least one matching news item."""
        ...

    async def facet_counts(self, dimension: Dimension, filters: NewsFilters) -> list[FacetValue]:
        """Values of ``dimension`` with at least one matching news item, most frequent first."""
        ...

    async def country_year_counts(self, filters: NewsFilters) -> list[CountryYearCount]:
        """Non-zero counts per (country, year)."""
        ...


# --- Use cases ---------------------------------------------------------------------------------


class ListNews:
    def __init__(self, queries: NewsQueries) -> None:
        self._queries = queries

    async def execute(
        self, filters: NewsFilters, *, after: NewsCursor | None = None, limit: int = 20
    ) -> NewsPage:
        limit = max(1, min(limit, MAX_PAGE_SIZE))
        # One extra card tells whether there is a next page without counting.
        cards = await self._queries.cards(filters, after=after, limit=limit + 1)
        items = tuple(cards[:limit])
        has_more = len(cards) > limit
        last = items[-1] if items else None
        cursor = NewsCursor(last.published_at, last.slug) if has_more and last else None
        return NewsPage(items=items, next_cursor=cursor)


class GetHistogram:
    def __init__(self, queries: NewsQueries) -> None:
        self._queries = queries

    async def execute(self, filters: NewsFilters) -> Histogram | None:
        """Monthly counts over the requested dates, or over the whole archive by default.

        The default range ignores filters so the time axis stays put while filtering and two
        histograms (e.g. to compare filters) always line up. None when there is no news.
        """
        archive = await self._queries.published_range()
        if archive is None:
            return None
        first = YearMonth.of(filters.published_from) if filters.published_from else archive[0]
        last = YearMonth.of(filters.published_to) if filters.published_to else archive[1]
        counts = {c.month: c.count for c in await self._queries.monthly_counts(filters)}
        buckets = []
        month = first
        while month <= last:
            buckets.append(MonthCount(month, counts.get(month, 0)))
            month = month.next()
        return Histogram(
            first=first,
            last=last,
            total=sum(bucket.count for bucket in buckets),
            buckets=tuple(buckets),
        )


class GetFacets:
    def __init__(self, queries: NewsQueries) -> None:
        self._queries = queries

    async def execute(self, filters: NewsFilters) -> Facets:
        return Facets(
            countries=await self._facet(Dimension.COUNTRY, filters),
            contexts=await self._facet(Dimension.CONTEXT, filters),
            tags=await self._facet(Dimension.TAG, filters),
        )

    async def _facet(self, dimension: Dimension, filters: NewsFilters) -> tuple[FacetValue, ...]:
        values = await self._queries.facet_counts(dimension, filters.without(dimension))
        # Selected values stay visible (with 0) even when other filters leave them empty.
        present = {value.value for value in values}
        missing = sorted(filters.selected(dimension) - present)
        return (*values, *(FacetValue(value=v, label=v, count=0) for v in missing))


class GetCountryYearMatrix:
    def __init__(self, queries: NewsQueries) -> None:
        self._queries = queries

    async def execute(self, filters: NewsFilters) -> list[CountryYearCount]:
        """Counts per country and year; the country filter does not apply (it is the row)."""
        return await self._queries.country_year_counts(filters.without(Dimension.COUNTRY))


class GetNewsDetail:
    def __init__(self, *, queries: NewsQueries, news: NewsRepository) -> None:
        self._queries = queries
        self._news = news

    async def execute(self, slug: str) -> NewsDetail | None:
        url = news_url(slug)
        article = await self._news.get_by_url(url)
        cards = await self._queries.cards_by_url([url])
        if article is None or not cards:
            return None
        links_to = [
            related.url
            for related in article.related_news
            if related.source is RelatedNewsSource.MANUAL and related.url != url
        ]
        linked_from = [u for u in await self._queries.linking_to(url) if u != url]
        related_cards = await self._queries.cards_by_url(links_to + linked_from)
        known = {card.url: card for card in related_cards}
        return NewsDetail(
            news=cards[0],
            subtitle=article.subtitle,
            authors=article.authors,
            thread=_thread(known, links_to=links_to, linked_from=linked_from),
            external_links=tuple(dict.fromkeys(u for u in links_to if u not in known)),
        )


def _thread(
    cards: dict[str, NewsCard], *, links_to: Sequence[str], linked_from: Sequence[str]
) -> tuple[ThreadItem, ...]:
    outgoing, incoming = set(links_to) & cards.keys(), set(linked_from) & cards.keys()
    items = [
        ThreadItem(
            relation=ThreadRelation.BOTH
            if url in outgoing and url in incoming
            else ThreadRelation.LINKS_TO
            if url in outgoing
            else ThreadRelation.LINKED_FROM,
            news=cards[url],
        )
        for url in outgoing | incoming
    ]
    return tuple(sorted(items, key=lambda item: (item.news.published_at, item.news.slug)))


@dataclass(frozen=True, slots=True)
class Timeline:
    """The timeline use cases, bundled for the API."""

    list_news: ListNews
    histogram: GetHistogram
    facets: GetFacets
    country_year: GetCountryYearMatrix
    detail: GetNewsDetail

    @classmethod
    def build(cls, *, queries: NewsQueries, news: NewsRepository) -> Self:
        return cls(
            list_news=ListNews(queries),
            histogram=GetHistogram(queries),
            facets=GetFacets(queries),
            country_year=GetCountryYearMatrix(queries),
            detail=GetNewsDetail(queries=queries, news=news),
        )
