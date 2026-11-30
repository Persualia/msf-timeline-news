from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from sqlalchemy import Column, Row, Table, delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from msf_timeline_news.domain.news import (
    SITE_TIMEZONE,
    Author,
    NewsArticle,
    RelatedNews,
    RelatedNewsSource,
    Tag,
)
from msf_timeline_news.domain.search import normalize_for_search
from msf_timeline_news.infrastructure.persistence.tables import (
    authors,
    contexts,
    countries,
    news,
    news_authors,
    news_contexts,
    news_countries,
    news_related,
    news_tags,
    tags,
)


@dataclass(frozen=True, slots=True)
class _Tagging:
    """A normalised tag table (countries, contexts) and its bridge table to news."""

    tags: Table
    link: Table
    tag_id: Column[int]

    async def replace(self, conn: AsyncConnection, news_id: int, names: Sequence[str]) -> None:
        await conn.execute(delete(self.link).where(self.link.c.news_id == news_id))
        unique_names = list(dict.fromkeys(names))
        if not unique_names:
            return
        await conn.execute(
            insert(self.tags)
            .values([{"name": name} for name in unique_names])
            .on_conflict_do_nothing(index_elements=[self.tags.c.name])
        )
        tag_ids = await conn.scalars(
            select(self.tags.c.id).where(self.tags.c.name.in_(unique_names))
        )
        await conn.execute(
            insert(self.link).values(
                [{"news_id": news_id, self.tag_id.name: tag_id} for tag_id in tag_ids]
            )
        )

    async def names(self, conn: AsyncConnection, news_id: int) -> tuple[str, ...]:
        query = (
            select(self.tags.c.name)
            .join(self.link, self.tag_id == self.tags.c.id)
            .where(self.link.c.news_id == news_id)
            .order_by(self.tags.c.name)
        )
        return tuple((await conn.scalars(query)).all())


@dataclass(frozen=True, slots=True)
class _OrderedTerms:
    """A normalised table of entries with a natural key (authors, tags), linked in page order.

    Non-key columns are refreshed on every upsert, so the latest parse wins.
    """

    terms: Table
    link: Table
    term_id: Column[int]
    key: str

    async def replace(
        self, conn: AsyncConnection, news_id: int, rows: Sequence[Mapping[str, Any]]
    ) -> None:
        await conn.execute(delete(self.link).where(self.link.c.news_id == news_id))
        unique_rows = list({row[self.key]: row for row in rows}.values())
        if not unique_rows:
            return
        insert_terms = insert(self.terms).values(unique_rows)
        upsert = insert_terms.on_conflict_do_update(
            index_elements=[self.terms.c[self.key]],
            set_={col: insert_terms.excluded[col] for col in unique_rows[0] if col != self.key},
        ).returning(self.terms.c.id, self.terms.c[self.key])
        ids = {key: term_id for term_id, key in await conn.execute(upsert)}
        await conn.execute(
            insert(self.link).values(
                [
                    {"news_id": news_id, self.term_id.name: ids[row[self.key]], "position": i}
                    for i, row in enumerate(unique_rows)
                ]
            )
        )

    async def rows(self, conn: AsyncConnection, news_id: int) -> Sequence[Row[Any]]:
        query = (
            select(self.terms)
            .join(self.link, self.term_id == self.terms.c.id)
            .where(self.link.c.news_id == news_id)
            .order_by(self.link.c.position)
        )
        return (await conn.execute(query)).all()


_COUNTRIES = _Tagging(countries, news_countries, news_countries.c.country_id)
_CONTEXTS = _Tagging(contexts, news_contexts, news_contexts.c.context_id)
_AUTHORS = _OrderedTerms(authors, news_authors, news_authors.c.author_id, key="name")
_TAGS = _OrderedTerms(tags, news_tags, news_tags.c.tag_id, key="url")


class PostgresNewsRepository:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def upsert(self, article: NewsArticle) -> None:
        local_published_at = article.published_at.astimezone(SITE_TIMEZONE)
        values = {
            "url": article.url,
            "title": article.title,
            "subtitle": article.subtitle,
            "published_at": article.published_at,
            "summary": article.summary,
            "image_url": article.image_url,
            "published_year": local_published_at.year,
            "published_month": local_published_at.month,
            "published_day": local_published_at.day,
            "medical_activities": list(article.medical_activities),
            "search_text": _search_text(article),
        }
        insert_news = insert(news).values(values)
        upsert = insert_news.on_conflict_do_update(
            index_elements=[news.c.url],
            set_={key: insert_news.excluded[key] for key in values if key != "url"},
        ).returning(news.c.id)
        async with self._engine.begin() as conn:
            news_id = (await conn.execute(upsert)).scalar_one()
            await _COUNTRIES.replace(conn, news_id, article.countries)
            await _CONTEXTS.replace(conn, news_id, article.contexts)
            await _AUTHORS.replace(conn, news_id, [asdict(author) for author in article.authors])
            await _TAGS.replace(
                conn, news_id, [asdict(tag) | {"slug": tag.slug} for tag in article.tags]
            )
            await conn.execute(delete(news_related).where(news_related.c.news_id == news_id))
            if article.related_news:
                await conn.execute(
                    insert(news_related).values(
                        [
                            {"news_id": news_id, "position": i} | asdict(related)
                            for i, related in enumerate(article.related_news)
                        ]
                    )
                )

    async def get_by_url(self, url: str) -> NewsArticle | None:
        async with self._engine.connect() as conn:
            row = (await conn.execute(select(news).where(news.c.url == url))).one_or_none()
            if row is None:
                return None
            return NewsArticle(
                url=row.url,
                title=row.title,
                subtitle=row.subtitle,
                published_at=row.published_at,
                summary=row.summary,
                image_url=row.image_url,
                authors=tuple(
                    Author(name=a.name, url=a.url) for a in await _AUTHORS.rows(conn, row.id)
                ),
                tags=tuple(Tag(name=t.name, url=t.url) for t in await _TAGS.rows(conn, row.id)),
                countries=await _COUNTRIES.names(conn, row.id),
                contexts=await _CONTEXTS.names(conn, row.id),
                medical_activities=tuple(row.medical_activities),
                related_news=tuple(
                    RelatedNews(url=related.url, source=RelatedNewsSource(related.source))
                    for related in await conn.execute(
                        select(news_related.c.url, news_related.c.source)
                        .where(news_related.c.news_id == row.id)
                        .order_by(news_related.c.position)
                    )
                ),
            )


def _search_text(article: NewsArticle) -> str:
    parts = (article.title, article.subtitle, article.summary, *(t.name for t in article.tags))
    return normalize_for_search(" ".join(part for part in parts if part))
