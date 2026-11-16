from collections.abc import Iterable, Mapping
from datetime import datetime
from itertools import batched

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from msf_timeline_news.domain.pages import PageStatus, StoredPage
from msf_timeline_news.infrastructure.persistence.tables import pages

# Keeps each INSERT well below PostgreSQL's 65535 bind-parameter limit.
_INSERT_CHUNK = 5_000


class PostgresPageStore:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def add_pending(self, urls: Iterable[str]) -> int:
        added = 0
        async with self._engine.begin() as conn:
            for chunk in batched(dict.fromkeys(urls), _INSERT_CHUNK, strict=False):
                result = await conn.execute(
                    insert(pages)
                    .values([{"url": url} for url in chunk])
                    .on_conflict_do_nothing(index_elements=[pages.c.url])
                    .returning(pages.c.url)
                )
                added += len(result.all())
        return added

    async def urls_to_fetch(self, *, limit: int | None, max_attempts: int | None) -> list[str]:
        retryable_error = (pages.c.status == PageStatus.ERROR) & pages.c.html.is_(None)
        if max_attempts is not None:
            retryable_error &= pages.c.attempts < max_attempts
        query = (
            select(pages.c.url)
            .where((pages.c.status == PageStatus.PENDING) | retryable_error)
            .order_by(pages.c.attempts, pages.c.url)
            .limit(limit)
        )
        async with self._engine.connect() as conn:
            return list((await conn.scalars(query)).all())

    async def save_html(self, url: str, *, html: str, fetched_at: datetime) -> None:
        await self._update(
            url,
            status=PageStatus.FETCHED,
            html=html,
            fetched_at=fetched_at,
            error=None,
            attempts=pages.c.attempts + 1,
        )

    async def mark_fetch_failed(self, url: str, *, error: str) -> None:
        await self._update(url, status=PageStatus.ERROR, error=error, attempts=pages.c.attempts + 1)

    async def pages_to_parse(
        self, *, include_parsed: bool, after_url: str | None, limit: int
    ) -> list[StoredPage]:
        query = (
            select(pages.c.url, pages.c.html)
            .where(pages.c.html.is_not(None))
            .order_by(pages.c.url)
            .limit(limit)
        )
        if not include_parsed:
            query = query.where(pages.c.status == PageStatus.FETCHED)
        if after_url is not None:
            query = query.where(pages.c.url > after_url)
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).all()
        return [StoredPage(url=row.url, html=row.html) for row in rows]

    async def mark_parsed(self, url: str, *, parsed_at: datetime) -> None:
        await self._update(url, status=PageStatus.PARSED, parsed_at=parsed_at, error=None)

    async def mark_parse_failed(self, url: str, *, error: str) -> None:
        await self._update(url, status=PageStatus.ERROR, error=error)

    async def count_by_status(self) -> Mapping[PageStatus, int]:
        query = select(pages.c.status, func.count()).group_by(pages.c.status)
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).all()
        return {PageStatus(status): count for status, count in rows}

    async def _update(self, url: str, **values: object) -> None:
        async with self._engine.begin() as conn:
            await conn.execute(update(pages).where(pages.c.url == url).values(**values))
