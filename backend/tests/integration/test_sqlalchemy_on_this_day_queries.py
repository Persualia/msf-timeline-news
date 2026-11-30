from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from msf_timeline_news.application.on_this_day import MonthDay
from msf_timeline_news.domain.news import NewsArticle, RelatedNews, RelatedNewsSource
from msf_timeline_news.infrastructure.persistence.news_queries import SqlAlchemyOnThisDayQueries
from msf_timeline_news.infrastructure.persistence.news_repository import PostgresNewsRepository
from msf_timeline_news.infrastructure.persistence.page_store import PostgresPageStore
from tests.fakes import make_article


def url(slug: str) -> str:
    return f"https://www.msf.es/noticia/{slug}"


def article(slug: str, published_at: datetime, **overrides: object) -> NewsArticle:
    values: dict[str, object] = {
        "published_at": published_at,
        "countries": (),
        "contexts": (),
        "tags": (),
        "related_news": (),
    }
    return make_article(url(slug), **(values | overrides))


ARTICLES = [
    article(
        "gaza",
        datetime(2012, 11, 20, 10, tzinfo=UTC),
        title="Emergencia en Gaza",
        subtitle="Entradilla",
        summary="Resumen",
        image_url="https://www.msf.es/gaza.jpg",
        countries=("Palestina", "Israel"),
        contexts=("Conflicto armado",),
        related_news=(
            RelatedNews(url("a"), RelatedNewsSource.MANUAL),
            RelatedNews(url("b"), RelatedNewsSource.MANUAL),
            RelatedNews(url("c"), RelatedNewsSource.AUTOMATIC),
        ),
    ),
    article("ebola", datetime(2014, 11, 20, 10, tzinfo=UTC), image_url=None),
    # 23:30 UTC on 19 November is the 20th in Madrid.
    article("late", datetime(2020, 11, 19, 23, 30, tzinfo=UTC)),
    # ...and 23:30 UTC on the 20th is already the 21st.
    article("next-day", datetime(2021, 11, 20, 23, 30, tzinfo=UTC)),
    article("december", datetime(2013, 12, 20, 10, tzinfo=UTC)),
]


@pytest.fixture
async def queries(db: AsyncEngine) -> SqlAlchemyOnThisDayQueries:
    await PostgresPageStore(db).add_pending(a.url for a in ARTICLES)
    repository = PostgresNewsRepository(db)
    for item in ARTICLES:
        await repository.upsert(item)
    return SqlAlchemyOnThisDayQueries(db)


async def test_stories_of_a_day_in_the_site_timezone(queries: SqlAlchemyOnThisDayQueries) -> None:
    stories = await queries.stories_on(MonthDay(11, 20), up_to_year=2026)

    assert sorted(s.url for s in stories) == [url("ebola"), url("gaza"), url("late")]


async def test_stories_stop_at_the_given_year(queries: SqlAlchemyOnThisDayQueries) -> None:
    stories = await queries.stories_on(MonthDay(11, 20), up_to_year=2014)

    assert sorted(s.url for s in stories) == [url("ebola"), url("gaza")]


async def test_story_carries_what_the_front_page_prints(
    queries: SqlAlchemyOnThisDayQueries,
) -> None:
    stories = await queries.stories_on(MonthDay(11, 20), up_to_year=2012)

    (story,) = stories
    assert story.title == "Emergencia en Gaza"
    assert (story.subtitle, story.summary) == ("Entradilla", "Resumen")
    assert story.published_at == datetime(2012, 11, 20, 10, tzinfo=UTC)
    assert story.image_url == "https://www.msf.es/gaza.jpg"
    assert story.countries == ("Israel", "Palestina")
    assert story.contexts == ("Conflicto armado",)
    # Only editor-picked related news count.
    assert story.related_count == 2


async def test_story_without_related_news_nor_image(queries: SqlAlchemyOnThisDayQueries) -> None:
    stories = await queries.stories_on(MonthDay(11, 20), up_to_year=2014)

    story = next(s for s in stories if s.url == url("ebola"))
    assert (story.related_count, story.image_url, story.countries) == (0, None, ())


async def test_no_stories_on_a_day_without_news(queries: SqlAlchemyOnThisDayQueries) -> None:
    assert await queries.stories_on(MonthDay(7, 1), up_to_year=2026) == []


async def test_story_counts_per_day(queries: SqlAlchemyOnThisDayQueries) -> None:
    days = [MonthDay(11, 19), MonthDay(11, 20), MonthDay(11, 21), MonthDay(12, 20)]

    assert await queries.story_counts(days, up_to_year=2026) == {
        MonthDay(11, 20): 3,
        MonthDay(11, 21): 1,
        MonthDay(12, 20): 1,
    }
    assert await queries.story_counts(days, up_to_year=2013) == {
        MonthDay(11, 20): 1,
        MonthDay(12, 20): 1,
    }
    assert await queries.story_counts([], up_to_year=2026) == {}


async def test_first_year_of_the_archive(queries: SqlAlchemyOnThisDayQueries) -> None:
    assert await queries.first_year() == 2012


async def test_first_year_is_none_without_news(db: AsyncEngine) -> None:
    assert await SqlAlchemyOnThisDayQueries(db).first_year() is None
