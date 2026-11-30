from datetime import date, datetime
from typing import Self

from pydantic import BaseModel, Field

from msf_timeline_news.application.on_this_day import Edition
from msf_timeline_news.application.timeline import (
    Facets,
    FacetValue,
    Histogram,
    NewsCard,
    NewsDetail,
    ThreadRelation,
)
from msf_timeline_news.domain.front_page import PlacedStory, Slot, Template
from msf_timeline_news.domain.health import HealthReport, HealthStatus
from msf_timeline_news.domain.news import TagKind, news_slug


class ComponentHealthResponse(BaseModel):
    name: str
    status: HealthStatus


class HealthResponse(BaseModel):
    status: HealthStatus
    version: str
    checked_at: datetime
    components: list[ComponentHealthResponse]

    @classmethod
    def from_domain(cls, report: HealthReport) -> Self:
        return cls(
            status=report.status,
            version=report.version,
            checked_at=report.checked_at,
            components=[
                ComponentHealthResponse(name=c.name, status=c.status) for c in report.components
            ],
        )


# --- Timeline ----------------------------------------------------------------------------------


class TagResponse(BaseModel):
    slug: str
    name: str
    kind: TagKind


class NewsCardResponse(BaseModel):
    slug: str
    url: str
    title: str
    published_at: datetime
    summary: str | None
    image_url: str | None
    is_blog_post: bool
    countries: list[str]
    contexts: list[str]
    tags: list[TagResponse]

    @classmethod
    def from_card(cls, card: NewsCard) -> Self:
        return cls(
            slug=card.slug,
            url=card.url,
            title=card.title,
            published_at=card.published_at,
            summary=card.summary,
            image_url=card.image_url,
            is_blog_post=card.is_blog_post,
            countries=list(card.countries),
            contexts=list(card.contexts),
            tags=[TagResponse(slug=t.slug, name=t.name, kind=t.kind) for t in card.tags],
        )


class NewsPageResponse(BaseModel):
    items: list[NewsCardResponse]
    # Pass it back as ``cursor`` to get the next page; null on the last page.
    next_cursor: str | None


class MonthCountResponse(BaseModel):
    month: str = Field(examples=["2014-08"])
    count: int


class HistogramResponse(BaseModel):
    # First and last month (YYYY-MM): the requested dates, or the whole archive by default.
    first: str | None
    last: str | None
    total: int
    buckets: list[MonthCountResponse]

    @classmethod
    def from_histogram(cls, histogram: Histogram | None) -> Self:
        if histogram is None:
            return cls(first=None, last=None, total=0, buckets=[])
        return cls(
            first=str(histogram.first),
            last=str(histogram.last),
            total=histogram.total,
            buckets=[
                MonthCountResponse(month=str(b.month), count=b.count) for b in histogram.buckets
            ],
        )


class FacetValueResponse(BaseModel):
    # Filter value: country or context name, or tag slug.
    value: str
    label: str
    count: int


class TagFacetValueResponse(FacetValueResponse):
    kind: TagKind | None


class FacetsResponse(BaseModel):
    countries: list[FacetValueResponse]
    contexts: list[FacetValueResponse]
    tags: list[TagFacetValueResponse]

    @classmethod
    def from_facets(cls, facets: Facets) -> Self:
        def values(items: tuple[FacetValue, ...]) -> list[FacetValueResponse]:
            return [FacetValueResponse(value=v.value, label=v.label, count=v.count) for v in items]

        return cls(
            countries=values(facets.countries),
            contexts=values(facets.contexts),
            tags=[
                TagFacetValueResponse(value=v.value, label=v.label, count=v.count, kind=v.kind)
                for v in facets.tags
            ],
        )


class CountryYearCountResponse(BaseModel):
    country: str
    year: int
    count: int


class CountryYearResponse(BaseModel):
    # Sparse matrix: only non-zero cells.
    cells: list[CountryYearCountResponse]


class AuthorResponse(BaseModel):
    name: str
    url: str | None


class ThreadItemResponse(BaseModel):
    relation: ThreadRelation
    news: NewsCardResponse


class NewsDetailResponse(NewsCardResponse):
    subtitle: str | None
    authors: list[AuthorResponse]
    # Editor-picked related news in either direction, oldest first.
    thread: list[ThreadItemResponse]
    # Editor-picked links to msf.es pages outside the timeline (videos, galleries...).
    external_links: list[str]

    @classmethod
    def from_detail(cls, detail: NewsDetail) -> Self:
        card = NewsCardResponse.from_card(detail.news)
        return cls(
            **card.model_dump(),
            subtitle=detail.subtitle,
            authors=[AuthorResponse(name=a.name, url=a.url) for a in detail.authors],
            thread=[
                ThreadItemResponse(relation=i.relation, news=NewsCardResponse.from_card(i.news))
                for i in detail.thread
            ],
            external_links=list(detail.external_links),
        )


# --- On this day -------------------------------------------------------------------------------


class YearCountResponse(BaseModel):
    year: int
    count: int


class OnThisDayStoryResponse(BaseModel):
    slug: str
    url: str
    title: str
    year: int
    years_ago: int
    # First place of the news item, if any.
    place: str | None
    # Where the front page prints it.
    slot: Slot

    @classmethod
    def from_placed(cls, placed: PlacedStory) -> Self:
        story = placed.story
        return cls(
            slug=news_slug(story.url),
            url=story.url,
            title=story.title,
            year=story.year,
            years_ago=placed.years_ago,
            place=story.place,
            slot=placed.slot,
        )


class OnThisDayResponse(BaseModel):
    date: date
    total: int
    # Years with news that day, oldest first.
    years: list[YearCountResponse]
    template: Template
    # Sheets of the paper: the front page plus the inside pages of the archive.
    pages: int
    # In reading order.
    stories: list[OnThisDayStoryResponse]

    @classmethod
    def from_edition(cls, edition: Edition) -> Self:
        page = edition.front_page
        return cls(
            date=edition.date,
            total=edition.total,
            years=[YearCountResponse(year=y.year, count=y.count) for y in edition.year_counts],
            template=page.template,
            pages=page.page_count,
            stories=[OnThisDayStoryResponse.from_placed(placed) for placed in page.stories],
        )
