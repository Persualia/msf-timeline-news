from dataclasses import replace
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from msf_timeline_news.domain.news import Author, Tag
from msf_timeline_news.infrastructure.persistence.news_repository import PostgresNewsRepository
from msf_timeline_news.infrastructure.persistence.page_store import PostgresPageStore
from msf_timeline_news.infrastructure.persistence.tables import (
    countries,
    news,
    news_countries,
    news_tags,
    tags,
)
from tests.fakes import make_article

A, B = "https://www.msf.es/noticia/a", "https://www.msf.es/noticia/b"


@pytest.fixture
async def repo(db: AsyncEngine) -> PostgresNewsRepository:
    await PostgresPageStore(db).add_pending([A, B])
    return PostgresNewsRepository(db)


async def test_round_trips_an_article(repo: PostgresNewsRepository) -> None:
    article = make_article(
        A,
        countries=("Sudán", "Chad"),
        contexts=("Conflicto",),
        medical_activities=("Nutrición",),
    )

    await repo.upsert(article)

    # Tags come back in alphabetical order.
    assert await repo.get_by_url(A) == replace(article, countries=("Chad", "Sudán"))


async def test_round_trips_an_article_without_optional_content(
    repo: PostgresNewsRepository,
) -> None:
    article = make_article(
        A,
        subtitle=None,
        authors=(),
        tags=(),
        image_url=None,
        related_news=(),
    )

    await repo.upsert(article)

    assert await repo.get_by_url(A) == article


async def test_authors_and_tags_keep_page_order(repo: PostgresNewsRepository) -> None:
    authors = (Author("Zoe", None), Author("Ana", "https://www.msf.es/autor/ana"))
    keywords = (
        Tag("Gambia", "https://www.msf.es/tema/gambia-0"),
        Tag("Gambia", "https://www.msf.es/tema/gambia"),
        Tag("Agua", "https://www.msf.es/tema/agua"),
    )

    await repo.upsert(make_article(A, authors=authors, tags=keywords))

    stored = await repo.get_by_url(A)
    assert stored is not None
    assert (stored.authors, stored.tags) == (authors, keywords)


async def test_tags_are_shared_by_url_and_renamed_by_the_latest_parse(
    repo: PostgresNewsRepository, db: AsyncEngine
) -> None:
    await repo.upsert(make_article(A, tags=(Tag("Covid", "https://www.msf.es/tema/covid"),)))
    await repo.upsert(make_article(B, tags=(Tag("COVID-19", "https://www.msf.es/tema/covid"),)))

    stored = await repo.get_by_url(A)
    assert stored is not None
    assert stored.tags == (Tag("COVID-19", "https://www.msf.es/tema/covid"),)
    async with db.connect() as conn:
        assert await conn.scalar(select(func.count()).select_from(tags)) == 1
        assert await conn.scalar(select(func.count()).select_from(news_tags)) == 2


async def test_get_by_url_returns_none_for_unknown_news(repo: PostgresNewsRepository) -> None:
    assert await repo.get_by_url(A) is None


async def test_upsert_replaces_fields_and_tags(repo: PostgresNewsRepository) -> None:
    await repo.upsert(make_article(A, title="v1", countries=("Sudán",)))

    await repo.upsert(make_article(A, title="v2", countries=("Chad",), contexts=(), summary=None))

    stored = await repo.get_by_url(A)
    assert stored is not None
    assert (stored.title, stored.countries, stored.contexts, stored.summary) == (
        "v2",
        ("Chad",),
        (),
        None,
    )


async def test_tags_are_shared_between_news(repo: PostgresNewsRepository, db: AsyncEngine) -> None:
    await repo.upsert(make_article(A, countries=("Sudán", "Sudán")))
    await repo.upsert(make_article(B, countries=("Sudán",)))

    async with db.connect() as conn:
        assert await conn.scalar(select(func.count()).select_from(countries)) == 1
        assert await conn.scalar(select(func.count()).select_from(news_countries)) == 2


async def test_timeline_can_be_filtered_by_country(
    repo: PostgresNewsRepository, db: AsyncEngine
) -> None:
    await repo.upsert(
        make_article(A, countries=("Sudán",), published_at=datetime(2020, 1, 1, tzinfo=UTC))
    )
    await repo.upsert(
        make_article(B, countries=("Chad",), published_at=datetime(2021, 1, 1, tzinfo=UTC))
    )

    query = (
        select(news.c.url)
        .join(news_countries, news_countries.c.news_id == news.c.id)
        .join(countries, countries.c.id == news_countries.c.country_id)
        .where(countries.c.name == "Chad")
        .order_by(news.c.published_at.desc())
    )
    async with db.connect() as conn:
        assert (await conn.scalars(query)).all() == [B]


async def test_news_must_belong_to_a_known_page(repo: PostgresNewsRepository) -> None:
    with pytest.raises(IntegrityError):
        await repo.upsert(make_article("https://www.msf.es/noticia/unknown"))
