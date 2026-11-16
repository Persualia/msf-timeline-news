from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from msf_timeline_news.domain.pages import PageStatus, StoredPage
from msf_timeline_news.infrastructure.persistence.page_store import PostgresPageStore
from msf_timeline_news.infrastructure.persistence.tables import pages
from tests.fakes import FIXED_NOW

A, B, C = (f"https://www.msf.es/noticia/{slug}" for slug in "abc")


@pytest.fixture
def store(db: AsyncEngine) -> PostgresPageStore:
    return PostgresPageStore(db)


async def page_row(db: AsyncEngine, url: str) -> dict[str, object]:
    async with db.connect() as conn:
        row = (await conn.execute(select(pages).where(pages.c.url == url))).one()
    return dict(row._mapping)


async def test_add_pending_is_idempotent(store: PostgresPageStore) -> None:
    assert await store.add_pending([A, B, A]) == 2
    assert await store.add_pending([B, C]) == 1
    assert await store.count_by_status() == {PageStatus.PENDING: 3}


async def test_add_pending_handles_more_urls_than_one_insert_chunk(
    store: PostgresPageStore,
) -> None:
    urls = [f"https://www.msf.es/noticia/{n}" for n in range(12_000)]

    assert await store.add_pending(urls) == 12_000


async def test_save_html_marks_the_page_fetched(store: PostgresPageStore, db: AsyncEngine) -> None:
    await store.add_pending([A])
    await store.mark_fetch_failed(A, error="429")

    await store.save_html(A, html="<html/>", fetched_at=FIXED_NOW)

    row = await page_row(db, A)
    assert row["status"] == PageStatus.FETCHED
    assert row["html"] == "<html/>"
    assert row["fetched_at"] == FIXED_NOW
    assert row["attempts"] == 2
    assert row["error"] is None


async def test_urls_to_fetch_returns_pending_then_retryable_errors(
    store: PostgresPageStore,
) -> None:
    await store.add_pending([A, B, C])
    await store.mark_fetch_failed(A, error="boom")
    await store.mark_fetch_failed(B, error="boom")
    await store.mark_fetch_failed(B, error="boom")

    assert await store.urls_to_fetch(limit=None, max_attempts=3) == [C, A, B]
    assert await store.urls_to_fetch(limit=None, max_attempts=2) == [C, A]
    assert await store.urls_to_fetch(limit=1, max_attempts=3) == [C]
    assert await store.urls_to_fetch(limit=None, max_attempts=None) == [C, A, B]


async def test_urls_to_fetch_skips_pages_that_already_have_html(
    store: PostgresPageStore,
) -> None:
    await store.add_pending([A, B])
    await store.save_html(A, html="broken", fetched_at=FIXED_NOW)
    await store.mark_parse_failed(A, error="no JSON-LD")

    assert await store.urls_to_fetch(limit=None, max_attempts=3) == [B]


async def test_pages_to_parse_paginates_by_url(store: PostgresPageStore) -> None:
    await store.add_pending([A, B, C])
    for url in (A, B, C):
        await store.save_html(url, html=f"<{url}>", fetched_at=FIXED_NOW)
    await store.mark_parsed(B, parsed_at=FIXED_NOW + timedelta(minutes=1))

    assert await store.pages_to_parse(include_parsed=False, after_url=None, limit=10) == [
        StoredPage(A, f"<{A}>"),
        StoredPage(C, f"<{C}>"),
    ]
    assert await store.pages_to_parse(include_parsed=True, after_url=A, limit=1) == [
        StoredPage(B, f"<{B}>")
    ]


async def test_count_by_status(store: PostgresPageStore) -> None:
    await store.add_pending([A, B, C])
    await store.save_html(A, html="<a/>", fetched_at=FIXED_NOW)
    await store.mark_parsed(A, parsed_at=FIXED_NOW)
    await store.mark_fetch_failed(B, error="boom")

    assert await store.count_by_status() == {
        PageStatus.PARSED: 1,
        PageStatus.ERROR: 1,
        PageStatus.PENDING: 1,
    }
