from datetime import UTC, date, datetime

import pytest

from msf_timeline_news.application.timeline import (
    CountryYearCount,
    FacetValue,
    GetCountryYearMatrix,
    GetFacets,
    GetHistogram,
    GetNewsDetail,
    ListNews,
    MonthCount,
    NewsCursor,
    NewsFilters,
    TagRef,
    ThreadRelation,
    YearMonth,
)
from msf_timeline_news.domain.news import RelatedNews, RelatedNewsSource, TagKind
from tests.fakes import InMemoryNewsQueries, InMemoryNewsRepository, make_article, make_card

EBOLA = TagRef(slug="ebola", name="Ébola", kind=TagKind.CONTEXT)


def at(year: int, month: int, day: int = 15) -> datetime:
    return datetime(year, month, day, 12, tzinfo=UTC)


@pytest.fixture
def queries() -> InMemoryNewsQueries:
    return InMemoryNewsQueries(
        cards_=[
            make_card("a", at(2014, 8), countries=("Sudán",), tags=(EBOLA,)),
            make_card("b", at(2014, 10), countries=("Guinea",), tags=(EBOLA,)),
            make_card("c", at(2014, 10), countries=("Sudán", "Chad")),
            make_card("d", at(2015, 1), countries=("Chad",), contexts=("Conflicto armado",)),
        ]
    )


# --- list --------------------------------------------------------------------------------------


async def test_list_pages_newest_first_with_a_cursor(queries: InMemoryNewsQueries) -> None:
    list_news = ListNews(queries)

    first = await list_news.execute(NewsFilters(), limit=3)
    second = await list_news.execute(NewsFilters(), after=first.next_cursor, limit=3)

    assert [card.slug for card in first.items] == ["d", "c", "b"]
    assert first.next_cursor == NewsCursor(at(2014, 10), "b")
    assert [card.slug for card in second.items] == ["a"]
    assert second.next_cursor is None


@pytest.mark.parametrize(("requested", "returned"), [(0, 1), (500, 4)])
async def test_list_clamps_the_page_size(
    queries: InMemoryNewsQueries, requested: int, returned: int
) -> None:
    page = await ListNews(queries).execute(NewsFilters(), limit=requested)

    assert len(page.items) == returned


# --- histogram ---------------------------------------------------------------------------------


async def test_histogram_spans_the_archive_and_fills_empty_months(
    queries: InMemoryNewsQueries,
) -> None:
    histogram = await GetHistogram(queries).execute(NewsFilters(countries=frozenset({"Sudán"})))

    assert histogram is not None
    assert (histogram.first, histogram.last, histogram.total) == (
        YearMonth(2014, 8),
        YearMonth(2015, 1),
        2,
    )
    assert [(str(b.month), b.count) for b in histogram.buckets] == [
        ("2014-08", 1),
        ("2014-09", 0),
        ("2014-10", 1),
        ("2014-11", 0),
        ("2014-12", 0),
        ("2015-01", 0),
    ]


async def test_histogram_uses_the_requested_dates(queries: InMemoryNewsQueries) -> None:
    filters = NewsFilters(published_from=date(2014, 9, 20), published_to=date(2014, 10, 31))

    histogram = await GetHistogram(queries).execute(filters)

    assert histogram is not None
    assert histogram.buckets == (
        MonthCount(YearMonth(2014, 9), 0),
        MonthCount(YearMonth(2014, 10), 2),
    )


async def test_histogram_of_an_empty_archive_is_none() -> None:
    assert await GetHistogram(InMemoryNewsQueries()).execute(NewsFilters()) is None


def test_year_month_rolls_over_and_uses_the_site_timezone() -> None:
    assert YearMonth(2014, 12).next() == YearMonth(2015, 1)
    # 23:30 UTC on 31 January is already February in Madrid.
    assert YearMonth.of(datetime(2020, 1, 31, 23, 30, tzinfo=UTC)) == YearMonth(2020, 2)


# --- facets ------------------------------------------------------------------------------------


async def test_each_facet_ignores_its_own_filter(queries: InMemoryNewsQueries) -> None:
    filters = NewsFilters(countries=frozenset({"Sudán"}), tags=frozenset({"ebola"}))

    facets = await GetFacets(queries).execute(filters)

    # Countries are counted with only the tag filter: news a and b.
    assert facets.countries == (
        FacetValue("Guinea", "Guinea", 1),
        FacetValue("Sudán", "Sudán", 1),
    )
    # Tags are counted with only the country filter: news a and c.
    assert facets.tags == (FacetValue("ebola", "Ébola", 1, TagKind.CONTEXT),)
    # Other facets get every filter: only news a.
    assert facets.contexts == ()


async def test_selected_values_without_matches_are_kept_with_zero(
    queries: InMemoryNewsQueries,
) -> None:
    filters = NewsFilters(contexts=frozenset({"Conflicto armado"}), tags=frozenset({"ebola"}))

    facets = await GetFacets(queries).execute(filters)

    assert facets.contexts == (FacetValue("Conflicto armado", "Conflicto armado", 0),)


async def test_country_year_matrix_ignores_the_country_filter(
    queries: InMemoryNewsQueries,
) -> None:
    filters = NewsFilters(countries=frozenset({"Guinea"}), published_to=date(2014, 12, 31))

    cells = await GetCountryYearMatrix(queries).execute(filters)

    assert cells == [
        CountryYearCount("Chad", 2014, 1),
        CountryYearCount("Guinea", 2014, 1),
        CountryYearCount("Sudán", 2014, 2),
    ]


# --- detail ------------------------------------------------------------------------------------


def related(slug: str, source: RelatedNewsSource = RelatedNewsSource.MANUAL) -> RelatedNews:
    return RelatedNews(url=f"https://www.msf.es/noticia/{slug}", source=source)


async def test_detail_thread_merges_both_directions_oldest_first(
    queries: InMemoryNewsQueries,
) -> None:
    news = InMemoryNewsRepository()
    await news.upsert(
        make_article(
            "https://www.msf.es/noticia/c",
            related_news=(
                related("d"),
                related("a"),
                related("b", RelatedNewsSource.AUTOMATIC),
                RelatedNews(url="https://www.msf.es/video/x", source=RelatedNewsSource.MANUAL),
            ),
        )
    )
    queries.links = {
        "https://www.msf.es/noticia/b": ["https://www.msf.es/noticia/c"],
        "https://www.msf.es/noticia/d": ["https://www.msf.es/noticia/c"],
    }

    detail = await GetNewsDetail(queries=queries, news=news).execute("c")

    assert detail is not None
    assert detail.news.slug == "c"
    assert [(item.news.slug, item.relation) for item in detail.thread] == [
        ("a", ThreadRelation.LINKS_TO),
        ("b", ThreadRelation.LINKED_FROM),
        ("d", ThreadRelation.BOTH),
    ]
    assert detail.external_links == ("https://www.msf.es/video/x",)


async def test_detail_of_unknown_news_is_none(queries: InMemoryNewsQueries) -> None:
    detail = GetNewsDetail(queries=queries, news=InMemoryNewsRepository())

    assert await detail.execute("nope") is None
