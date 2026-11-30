"""Read queries (NewsQueries, OnThisDayQueries) over the relational schema, in portable
SQLAlchemy Core.

Only standard SQL is used (joins, IN/EXISTS subqueries, GROUP BY, LIKE, CASE), so the same
adapter should run on any database SQLAlchemy supports: accent-insensitive search relies on the
precomputed ``news.search_text`` and calendar grouping and lookups on ``published_year``,
``published_month`` and ``published_day``.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, case, func, literal, null, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from msf_timeline_news.application.on_this_day import MonthDay
from msf_timeline_news.application.timeline import (
    CountryYearCount,
    Dimension,
    FacetValue,
    MonthCount,
    NewsCard,
    NewsCursor,
    NewsFilters,
    TagRef,
    YearMonth,
)
from msf_timeline_news.domain.front_page import Story
from msf_timeline_news.domain.news import (
    BLOG_TAG_SLUG,
    EXTRA_PLACE_TAGS,
    RelatedNewsSource,
    TagKind,
    news_slug,
    news_url,
)
from msf_timeline_news.infrastructure.persistence.tables import (
    contexts,
    countries,
    news,
    news_contexts,
    news_countries,
    news_related,
    news_tags,
    tags,
)

# TagKind rule (see its docstring), evaluated by the database so facets can group on it.
_TAG_KIND = case(
    (
        or_(tags.c.name.in_(select(countries.c.name)), tags.c.name.in_(sorted(EXTRA_PLACE_TAGS))),
        literal(TagKind.PLACE.value),
    ),
    (tags.c.name.in_(select(contexts.c.name)), literal(TagKind.CONTEXT.value)),
    else_=literal(TagKind.TOPIC.value),
)

_CARD_COLUMNS = (
    news.c.id,
    news.c.url,
    news.c.title,
    news.c.published_at,
    func.coalesce(news.c.summary, news.c.subtitle).label("summary"),
    news.c.image_url,
)


class SqlAlchemyNewsQueries:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def cards(
        self, filters: NewsFilters, *, after: NewsCursor | None, limit: int
    ) -> list[NewsCard]:
        query = (
            select(*_CARD_COLUMNS)
            .where(*_conditions(filters))
            .order_by(news.c.published_at.desc(), news.c.url.desc())
            .limit(limit)
        )
        if after is not None:
            # Expanded row-value comparison: (a, b) < (x, y) is not supported everywhere.
            after_url = news_url(after.slug)
            query = query.where(
                or_(
                    news.c.published_at < after.published_at,
                    and_(news.c.published_at == after.published_at, news.c.url < after_url),
                )
            )
        return await self._cards(query)

    async def cards_by_url(self, urls: Iterable[str]) -> list[NewsCard]:
        unique_urls = list(dict.fromkeys(urls))
        if not unique_urls:
            return []
        return await self._cards(select(*_CARD_COLUMNS).where(news.c.url.in_(unique_urls)))

    async def linking_to(self, url: str) -> list[str]:
        query = (
            select(news.c.url)
            .join(news_related, news_related.c.news_id == news.c.id)
            .where(
                news_related.c.url == url,
                news_related.c.source == RelatedNewsSource.MANUAL.value,
            )
            .distinct()
        )
        async with self._engine.connect() as conn:
            return list((await conn.scalars(query)).all())

    async def published_range(self) -> tuple[YearMonth, YearMonth] | None:
        query = select(func.min(news.c.published_at), func.max(news.c.published_at))
        async with self._engine.connect() as conn:
            first, last = (await conn.execute(query)).one()
        if first is None or last is None:
            return None
        return YearMonth.of(first), YearMonth.of(last)

    async def monthly_counts(self, filters: NewsFilters) -> list[MonthCount]:
        year, month = news.c.published_year, news.c.published_month
        query = select(year, month, func.count()).where(*_conditions(filters)).group_by(year, month)
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).all()
        return [MonthCount(YearMonth(y, m), count) for y, m, count in rows]

    async def facet_counts(self, dimension: Dimension, filters: NewsFilters) -> list[FacetValue]:
        matching = select(news.c.id).where(*_conditions(filters))
        count = func.count().label("count")
        query: Select[Any]
        match dimension:
            case Dimension.COUNTRY | Dimension.CONTEXT:
                terms, link, term_id = _NAMED_DIMENSIONS[dimension]
                label = terms.c.name
                query = (
                    select(terms.c.name.label("value"), null().label("kind"), count)
                    .join(link, term_id == terms.c.id)
                    .where(link.c.news_id.in_(matching))
                    .group_by(terms.c.name)
                )
            case Dimension.TAG:
                label = tags.c.name
                query = (
                    select(tags.c.slug.label("value"), _TAG_KIND.label("kind"), count)
                    .join(news_tags, news_tags.c.tag_id == tags.c.id)
                    .where(news_tags.c.news_id.in_(matching))
                    .group_by(tags.c.slug, tags.c.name)
                )
        query = query.add_columns(label.label("label")).order_by(count.desc(), label)
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).all()
        return [
            FacetValue(
                value=row.value,
                label=row.label,
                count=row.count,
                kind=TagKind(row.kind) if row.kind else None,
            )
            for row in rows
        ]

    async def country_year_counts(self, filters: NewsFilters) -> list[CountryYearCount]:
        query = (
            select(countries.c.name, news.c.published_year, func.count())
            .join(news_countries, news_countries.c.country_id == countries.c.id)
            .join(news, news.c.id == news_countries.c.news_id)
            .where(*_conditions(filters))
            .group_by(countries.c.name, news.c.published_year)
            .order_by(countries.c.name, news.c.published_year)
        )
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).all()
        return [CountryYearCount(country=c, year=y, count=n) for c, y, n in rows]

    async def _cards(self, query: Select[Any]) -> list[NewsCard]:
        """Runs a query over ``_CARD_COLUMNS`` and attaches places, contexts and keywords."""
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).all()
            ids = [row.id for row in rows]
            if not ids:
                return []
            place_names = await _names(conn, ids, Dimension.COUNTRY)
            context_names = await _names(conn, ids, Dimension.CONTEXT)
            keyword_rows = await conn.execute(
                select(news_tags.c.news_id, tags.c.slug, tags.c.name, _TAG_KIND)
                .join(tags, tags.c.id == news_tags.c.tag_id)
                .where(news_tags.c.news_id.in_(ids))
                .order_by(news_tags.c.news_id, news_tags.c.position)
            )
        keywords: defaultdict[int, list[TagRef]] = defaultdict(list)
        for news_id, slug, name, kind in keyword_rows:
            keywords[news_id].append(TagRef(slug=slug, name=name, kind=TagKind(kind)))
        return [
            NewsCard(
                slug=news_slug(row.url),
                url=row.url,
                title=row.title,
                published_at=row.published_at,
                summary=row.summary,
                image_url=row.image_url,
                is_blog_post=any(tag.slug == BLOG_TAG_SLUG for tag in keywords[row.id]),
                countries=tuple(place_names[row.id]),
                contexts=tuple(context_names[row.id]),
                tags=tuple(keywords[row.id]),
            )
            for row in rows
        ]


class SqlAlchemyOnThisDayQueries:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def stories_on(self, day: MonthDay, *, up_to_year: int) -> list[Story]:
        related = (
            select(news_related.c.news_id, func.count().label("related_count"))
            .where(news_related.c.source == RelatedNewsSource.MANUAL.value)
            .group_by(news_related.c.news_id)
            .subquery()
        )
        query = (
            select(
                news.c.id,
                news.c.url,
                news.c.title,
                news.c.subtitle,
                news.c.summary,
                news.c.published_at,
                news.c.image_url,
                func.coalesce(related.c.related_count, 0).label("related_count"),
            )
            .outerjoin(related, related.c.news_id == news.c.id)
            .where(*_on_day(day), news.c.published_year <= up_to_year)
        )
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).all()
            ids = [row.id for row in rows]
            if not ids:
                return []
            place_names = await _names(conn, ids, Dimension.COUNTRY)
            context_names = await _names(conn, ids, Dimension.CONTEXT)
        return [
            Story(
                url=row.url,
                title=row.title,
                subtitle=row.subtitle,
                summary=row.summary,
                published_at=row.published_at,
                image_url=row.image_url,
                countries=tuple(place_names[row.id]),
                contexts=tuple(context_names[row.id]),
                related_count=row.related_count,
            )
            for row in rows
        ]

    async def story_counts(
        self, days: Sequence[MonthDay], *, up_to_year: int
    ) -> dict[MonthDay, int]:
        if not days:
            return {}
        month, day = news.c.published_month, news.c.published_day
        query = (
            select(month, day, func.count())
            .where(or_(*(and_(*_on_day(d)) for d in days)), news.c.published_year <= up_to_year)
            .group_by(month, day)
        )
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).all()
        return {MonthDay(m, d): count for m, d, count in rows}

    async def first_year(self) -> int | None:
        async with self._engine.connect() as conn:
            year: int | None = await conn.scalar(select(func.min(news.c.published_year)))
        return year


def _on_day(day: MonthDay) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
    return news.c.published_month == day.month, news.c.published_day == day.day


_NAMED_DIMENSIONS = {
    Dimension.COUNTRY: (countries, news_countries, news_countries.c.country_id),
    Dimension.CONTEXT: (contexts, news_contexts, news_contexts.c.context_id),
}


async def _names(
    conn: AsyncConnection, ids: Sequence[int], dimension: Dimension
) -> dict[int, list[str]]:
    terms, link, term_id = _NAMED_DIMENSIONS[dimension]
    rows = await conn.execute(
        select(link.c.news_id, terms.c.name)
        .join(terms, terms.c.id == term_id)
        .where(link.c.news_id.in_(ids))
        .order_by(link.c.news_id, terms.c.name)
    )
    names: defaultdict[int, list[str]] = defaultdict(list)
    for news_id, name in rows:
        names[news_id].append(name)
    return names


def _conditions(filters: NewsFilters) -> list[ColumnElement[bool]]:
    """WHERE clauses over ``news`` implementing NewsFilters (OR within, AND across)."""
    conditions: list[ColumnElement[bool]] = []
    for dimension in Dimension:
        if selected := filters.selected(dimension):
            conditions.append(news.c.id.in_(_news_ids_with(dimension, selected)))
    conditions.extend(
        news.c.search_text.contains(term, autoescape=True) for term in filters.search_terms
    )
    if (since := filters.published_since) is not None:
        conditions.append(news.c.published_at >= since)
    if (before := filters.published_before) is not None:
        conditions.append(news.c.published_at < before)
    if filters.is_blog is not None:
        blog = news.c.id.in_(_news_ids_with(Dimension.TAG, {BLOG_TAG_SLUG}))
        conditions.append(blog if filters.is_blog else ~blog)
    return conditions


def _news_ids_with(dimension: Dimension, values: Iterable[str]) -> Select[Any]:
    if dimension is Dimension.TAG:
        return (
            select(news_tags.c.news_id)
            .join(tags, tags.c.id == news_tags.c.tag_id)
            .where(tags.c.slug.in_(sorted(values)))
        )
    terms, link, term_id = _NAMED_DIMENSIONS[dimension]
    return (
        select(link.c.news_id)
        .join(terms, terms.c.id == term_id)
        .where(terms.c.name.in_(sorted(values)))
    )
