""" "Tal día como hoy": the news published on a day of the year, as a newspaper front page."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from typing import Protocol, Self

from msf_timeline_news.application.ports import Clock
from msf_timeline_news.domain.front_page import FrontPage, Story, plan_front_page
from msf_timeline_news.domain.news import SITE_TIMEZONE

# Days before and after an edition without news whose counts are printed instead.
_NEARBY_DAYS = 3


@dataclass(frozen=True, slots=True)
class MonthDay:
    month: int
    day: int

    @classmethod
    def of(cls, value: date) -> Self:
        return cls(value.month, value.day)


@dataclass(frozen=True, slots=True)
class YearCount:
    year: int
    count: int


@dataclass(frozen=True, slots=True)
class DayCount:
    day: date
    count: int


@dataclass(frozen=True, slots=True)
class Edition:
    """The paper of one date: news of that day and month, published that year or earlier."""

    date: date
    front_page: FrontPage
    # Years with news, oldest first.
    year_counts: tuple[YearCount, ...]
    # Year of the oldest news in the whole archive; None when the archive is empty.
    archive_first_year: int | None
    # Counts of the days around the edition; only looked up when it has no news.
    nearby_days: tuple[DayCount, ...] = ()

    @property
    def total(self) -> int:
        return sum(item.count for item in self.year_counts)


class Paper(StrEnum):
    SEPIA = "sepia"
    # No background nor texture: saves ink when printing.
    WHITE = "white"


class Medium(StrEnum):
    """Where the document will be read; only the campaign tags of the advert depend on it."""

    WEB = "web"
    # Converted to PDF by the server (a printout from the browser is still the web document).
    PDF = "pdf"


class OnThisDayQueries(Protocol):
    async def stories_on(self, day: MonthDay, *, up_to_year: int) -> list[Story]:
        """News published on ``day`` (site's timezone) in ``up_to_year`` or before, any order."""
        ...

    async def story_counts(
        self, days: Sequence[MonthDay], *, up_to_year: int
    ) -> dict[MonthDay, int]:
        """News per day up to ``up_to_year``; days without news are omitted."""
        ...

    async def first_year(self) -> int | None:
        """Year of the oldest stored news; None when there is none."""
        ...


class FrontPageRenderer(Protocol):
    """Turns an edition into one self-contained HTML document, ready to print or convert to PDF."""

    def render(self, edition: Edition, *, paper: Paper, medium: Medium = Medium.WEB) -> str: ...


class GetEdition:
    def __init__(self, *, queries: OnThisDayQueries, clock: Clock) -> None:
        self._queries = queries
        self._clock = clock

    async def execute(self, day: date | None = None) -> Edition:
        """The edition of ``day``; today's (in the site's timezone) by default.

        An edition does not know the future: it only carries news up to its own year.
        """
        day = day or self._clock.now().astimezone(SITE_TIMEZONE).date()
        stories = await self._queries.stories_on(MonthDay.of(day), up_to_year=day.year)
        per_year = Counter(story.year for story in stories)
        return Edition(
            date=day,
            front_page=plan_front_page(stories, day),
            year_counts=tuple(YearCount(year, per_year[year]) for year in sorted(per_year)),
            archive_first_year=await self._queries.first_year(),
            nearby_days=() if stories else await self._nearby_days(day),
        )

    async def _nearby_days(self, day: date) -> tuple[DayCount, ...]:
        days = [
            day + timedelta(days=offset)
            for offset in range(-_NEARBY_DAYS, _NEARBY_DAYS + 1)
            if offset != 0
        ]
        counts = await self._queries.story_counts(
            [MonthDay.of(d) for d in days], up_to_year=day.year
        )
        return tuple(DayCount(d, counts.get(MonthDay.of(d), 0)) for d in days)


class RenderFrontPage:
    def __init__(self, *, get_edition: GetEdition, renderer: FrontPageRenderer) -> None:
        self._get_edition = get_edition
        self._renderer = renderer

    async def execute(
        self, day: date | None = None, *, paper: Paper = Paper.SEPIA, medium: Medium = Medium.WEB
    ) -> str:
        edition = await self._get_edition.execute(day)
        return self._renderer.render(edition, paper=paper, medium=medium)


@dataclass(frozen=True, slots=True)
class OnThisDay:
    """The "on this day" use cases, bundled for the API."""

    edition: GetEdition
    front_page: RenderFrontPage

    @classmethod
    def build(cls, *, queries: OnThisDayQueries, renderer: FrontPageRenderer, clock: Clock) -> Self:
        get_edition = GetEdition(queries=queries, clock=clock)
        return cls(
            edition=get_edition,
            front_page=RenderFrontPage(get_edition=get_edition, renderer=renderer),
        )
