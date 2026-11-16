from datetime import UTC, date, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from msf_timeline_news.application.timeline import (
    CountryYearCount,
    Dimension,
    FacetValue,
    MonthCount,
    NewsCursor,
    NewsFilters,
    TagRef,
    YearMonth,
)
from msf_timeline_news.domain.news import (
    BLOG_TAG_URL,
    NewsArticle,
    RelatedNews,
    RelatedNewsSource,
    Tag,
    TagKind,
)
from msf_timeline_news.infrastructure.persistence.news_queries import SqlAlchemyNewsQueries
from msf_timeline_news.infrastructure.persistence.news_repository import PostgresNewsRepository
from msf_timeline_news.infrastructure.persistence.page_store import PostgresPageStore
from tests.fakes import make_article

SUDAN_TAG = Tag("Sudán", "https://www.msf.es/tema/sudan")
CONFLICT_TAG = Tag("Conflicto armado", "https://www.msf.es/tema/conflicto-armado")
GAZA_TAG = Tag("Gaza", "https://www.msf.es/tema/gaza")
ROHINGYA_TAG = Tag("Rohinyás", "https://www.msf.es/tema/rohinyas")
BLOG_TAG = Tag("El blog solidario", BLOG_TAG_URL)


def url(slug: str) -> str:
    return f"https://www.msf.es/noticia/{slug}"


def article(slug: str, published_at: datetime, **overrides: object) -> NewsArticle:
    values: dict[str, object] = {
        "title": f"Titular {slug}",
        "subtitle": None,
        "summary": None,
        "published_at": published_at,
        "countries": (),
        "contexts": (),
        "tags": (),
        "related_news": (),
    }
    return make_article(url(slug), **(values | overrides))


ARTICLES = [
    article(
        "a",
        datetime(2014, 8, 10, tzinfo=UTC),
        title="Brote de cólera en Sudán",
        countries=("Sudán",),
        contexts=("Conflicto armado",),
        tags=(SUDAN_TAG, CONFLICT_TAG, ROHINGYA_TAG),
        related_news=(
            RelatedNews(url("b"), RelatedNewsSource.MANUAL),
            RelatedNews(url("c"), RelatedNewsSource.AUTOMATIC),
        ),
    ),
    article(
        "b",
        datetime(2014, 10, 1, tzinfo=UTC),
        summary="Ayuda al 100% de la población",
        countries=("Chad",),
        tags=(GAZA_TAG,),
    ),
    article(
        "c",
        datetime(2014, 10, 1, tzinfo=UTC),
        subtitle="Solo subtítulo",
        countries=("Sudán", "Chad"),
        tags=(BLOG_TAG,),
        related_news=(RelatedNews(url("b"), RelatedNewsSource.MANUAL),),
    ),
    # 23:30 UTC on 31 January is 1 February in Madrid.
    article("d", datetime(2020, 1, 31, 23, 30, tzinfo=UTC), contexts=("Conflicto armado",)),
]


@pytest.fixture
async def queries(db: AsyncEngine) -> SqlAlchemyNewsQueries:
    await PostgresPageStore(db).add_pending(a.url for a in ARTICLES)
    repository = PostgresNewsRepository(db)
    for item in ARTICLES:
        await repository.upsert(item)
    return SqlAlchemyNewsQueries(db)


async def slugs(queries: SqlAlchemyNewsQueries, filters: NewsFilters) -> list[str]:
    return [card.slug for card in await queries.cards(filters, after=None, limit=10)]


async def test_cards_are_newest_first_with_ties_by_slug(queries: SqlAlchemyNewsQueries) -> None:
    assert await slugs(queries, NewsFilters()) == ["d", "c", "b", "a"]


async def test_keyset_pagination_resumes_inside_a_tie(queries: SqlAlchemyNewsQueries) -> None:
    after = NewsCursor(datetime(2014, 10, 1, tzinfo=UTC), "c")

    cards = await queries.cards(NewsFilters(), after=after, limit=10)

    assert [card.slug for card in cards] == ["b", "a"]


async def test_card_content(queries: SqlAlchemyNewsQueries) -> None:
    (a,) = await queries.cards_by_url([url("a")])
    (c,) = await queries.cards_by_url([url("c")])

    assert (a.title, a.countries, a.contexts) == (
        "Brote de cólera en Sudán",
        ("Sudán",),
        ("Conflicto armado",),
    )
    assert a.tags == (
        TagRef("sudan", "Sudán", TagKind.PLACE),
        TagRef("conflicto-armado", "Conflicto armado", TagKind.CONTEXT),
        TagRef("rohinyas", "Rohinyás", TagKind.TOPIC),
    )
    # The subtitle stands in for a missing summary.
    assert (c.summary, c.is_blog_post, a.is_blog_post) == ("Solo subtítulo", True, False)


async def test_hand_listed_places_are_places(queries: SqlAlchemyNewsQueries) -> None:
    (b,) = await queries.cards_by_url([url("b")])

    assert b.tags == (TagRef("gaza", "Gaza", TagKind.PLACE),)


async def test_values_of_a_dimension_are_alternatives(queries: SqlAlchemyNewsQueries) -> None:
    filters = NewsFilters(countries=frozenset({"Chad", "Sudán"}))

    assert await slugs(queries, filters) == ["c", "b", "a"]


async def test_dimensions_are_combined(queries: SqlAlchemyNewsQueries) -> None:
    filters = NewsFilters(countries=frozenset({"Chad", "Sudán"}), tags=frozenset({"gaza"}))

    assert await slugs(queries, filters) == ["b"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("COLERA sudan", ["a"]),
        ("rohinyas", ["a"]),
        ("subtitulo", ["c"]),
        ("100%", ["b"]),
        ("%", ["b"]),
        ("sudan chad", []),
    ],
)
async def test_text_ignores_case_and_accents_and_needs_every_word(
    queries: SqlAlchemyNewsQueries, text: str, expected: list[str]
) -> None:
    assert await slugs(queries, NewsFilters(text=text)) == expected


async def test_dates_are_days_in_the_site_timezone(queries: SqlAlchemyNewsQueries) -> None:
    january = NewsFilters(published_from=date(2020, 1, 1), published_to=date(2020, 1, 31))
    february = NewsFilters(published_from=date(2020, 2, 1), published_to=date(2020, 2, 1))

    assert await slugs(queries, january) == []
    assert await slugs(queries, february) == ["d"]


@pytest.mark.parametrize(("is_blog", "expected"), [(True, ["c"]), (False, ["d", "b", "a"])])
async def test_blog_filter(
    queries: SqlAlchemyNewsQueries, is_blog: bool, expected: list[str]
) -> None:
    assert await slugs(queries, NewsFilters(is_blog=is_blog)) == expected


async def test_monthly_counts_and_range_use_the_site_timezone(
    queries: SqlAlchemyNewsQueries,
) -> None:
    counts = await queries.monthly_counts(NewsFilters())

    assert sorted(counts, key=lambda c: c.month) == [
        MonthCount(YearMonth(2014, 8), 1),
        MonthCount(YearMonth(2014, 10), 2),
        MonthCount(YearMonth(2020, 2), 1),
    ]
    assert await queries.published_range() == (YearMonth(2014, 8), YearMonth(2020, 2))


async def test_facet_counts(queries: SqlAlchemyNewsQueries) -> None:
    filters = NewsFilters(published_to=date(2014, 12, 31))

    assert await queries.facet_counts(Dimension.COUNTRY, filters) == [
        FacetValue("Chad", "Chad", 2),
        FacetValue("Sudán", "Sudán", 2),
    ]
    assert await queries.facet_counts(Dimension.CONTEXT, filters) == [
        FacetValue("Conflicto armado", "Conflicto armado", 1)
    ]
    tags = await queries.facet_counts(Dimension.TAG, filters)
    assert [(t.value, t.kind, t.count) for t in tags] == [
        ("conflicto-armado", TagKind.CONTEXT, 1),
        ("blog-solidario", TagKind.TOPIC, 1),
        ("gaza", TagKind.PLACE, 1),
        ("rohinyas", TagKind.TOPIC, 1),
        ("sudan", TagKind.PLACE, 1),
    ]


async def test_country_year_counts(queries: SqlAlchemyNewsQueries) -> None:
    assert await queries.country_year_counts(NewsFilters()) == [
        CountryYearCount("Chad", 2014, 2),
        CountryYearCount("Sudán", 2014, 2),
    ]


async def test_linking_to_follows_manual_links_only(queries: SqlAlchemyNewsQueries) -> None:
    assert sorted(await queries.linking_to(url("b"))) == [url("a"), url("c")]
    assert await queries.linking_to(url("c")) == []


async def test_empty_archive(db: AsyncEngine) -> None:
    queries = SqlAlchemyNewsQueries(db)

    assert await queries.published_range() is None
    assert await queries.cards_by_url([]) == []
