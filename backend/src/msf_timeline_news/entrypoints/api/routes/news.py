from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from msf_timeline_news.application.timeline import MAX_PAGE_SIZE
from msf_timeline_news.entrypoints.api.cursor import (
    InvalidCursorError,
    decode_cursor,
    encode_cursor,
)
from msf_timeline_news.entrypoints.api.dependencies import (
    NewsFiltersDep,
    NewsFiltersWithoutCountryDep,
    TimelineDep,
)
from msf_timeline_news.entrypoints.api.schemas import (
    CountryYearCountResponse,
    CountryYearResponse,
    FacetsResponse,
    HistogramResponse,
    NewsCardResponse,
    NewsDetailResponse,
    NewsPageResponse,
)

router = APIRouter(prefix="/news", tags=["news"])


@router.get("", responses={status.HTTP_400_BAD_REQUEST: {"description": "Invalid cursor"}})
async def list_news(
    timeline: TimelineDep,
    filters: NewsFiltersDep,
    cursor: Annotated[
        str | None, Query(description="``next_cursor`` of the previous page.")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 20,
) -> NewsPageResponse:
    """News cards, newest first, paginated by cursor."""
    try:
        after = decode_cursor(cursor) if cursor else None
    except InvalidCursorError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid cursor") from exc
    page = await timeline.list_news.execute(filters, after=after, limit=limit)
    return NewsPageResponse(
        items=[NewsCardResponse.from_card(card) for card in page.items],
        next_cursor=encode_cursor(page.next_cursor) if page.next_cursor else None,
    )


@router.get("/histogram")
async def news_histogram(timeline: TimelineDep, filters: NewsFiltersDep) -> HistogramResponse:
    """Matching news per month, with empty months, over the requested dates or the archive."""
    return HistogramResponse.from_histogram(await timeline.histogram.execute(filters))


@router.get("/facets")
async def news_facets(timeline: TimelineDep, filters: NewsFiltersDep) -> FacetsResponse:
    """Counts per country, context and tag; each facet ignores its own filter (disjunctive)."""
    return FacetsResponse.from_facets(await timeline.facets.execute(filters))


@router.get("/country-year")
async def news_country_year(
    timeline: TimelineDep, filters: NewsFiltersWithoutCountryDep
) -> CountryYearResponse:
    """Matching news per country and year (non-zero cells only)."""
    cells = await timeline.country_year.execute(filters)
    return CountryYearResponse(
        cells=[
            CountryYearCountResponse(country=c.country, year=c.year, count=c.count) for c in cells
        ]
    )


@router.get("/{slug}", responses={status.HTTP_404_NOT_FOUND: {"description": "Unknown news"}})
async def get_news(timeline: TimelineDep, slug: str) -> NewsDetailResponse:
    """A news item with its thread: editor-picked related news in both directions."""
    detail = await timeline.detail.execute(slug)
    if detail is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "News not found")
    return NewsDetailResponse.from_detail(detail)
