from datetime import UTC, date, datetime

from msf_timeline_news.application.on_this_day import DayCount, Medium, Paper, YearCount
from msf_timeline_news.domain.front_page import Template
from tests.fakes import make_on_this_day, make_story

STORIES = [
    make_story("a", 2012),
    make_story("b", 2012),
    make_story("c", 2019),
    make_story("future", 2027),
    make_story("other-day", 2015, day=21),
    make_story("other-day-2", 2016, day=21),
    make_story("days-before", 2016, day=18),
]


async def test_edition_gathers_the_news_of_that_day_up_to_its_year() -> None:
    edition = await make_on_this_day(STORIES).edition.execute(date(2026, 11, 20))

    assert edition.date == date(2026, 11, 20)
    assert sorted(p.story.url[-1] for p in edition.front_page.stories) == ["a", "b", "c"]
    assert edition.year_counts == (YearCount(2012, 2), YearCount(2019, 1))
    assert edition.total == 3
    assert edition.archive_first_year == 2012
    assert edition.nearby_days == ()


async def test_edition_does_not_know_the_future() -> None:
    edition = await make_on_this_day(STORIES).edition.execute(date(2015, 11, 20))

    assert edition.year_counts == (YearCount(2012, 2),)


async def test_edition_defaults_to_today_in_the_site_timezone() -> None:
    # 23:30 UTC on 19 November is already the 20th in Madrid.
    now = datetime(2026, 11, 19, 23, 30, tzinfo=UTC)

    edition = await make_on_this_day(STORIES, now=now).edition.execute()

    assert edition.date == date(2026, 11, 20)


async def test_edition_without_news_reports_the_days_around_it() -> None:
    edition = await make_on_this_day(STORIES).edition.execute(date(2026, 11, 19))

    assert edition.front_page.template is Template.EMPTY
    assert edition.total == 0
    assert edition.nearby_days == (
        DayCount(date(2026, 11, 16), 0),
        DayCount(date(2026, 11, 17), 0),
        DayCount(date(2026, 11, 18), 1),
        DayCount(date(2026, 11, 20), 3),
        DayCount(date(2026, 11, 21), 2),
        DayCount(date(2026, 11, 22), 0),
    )


async def test_front_page_is_rendered_for_the_requested_paper() -> None:
    html = await make_on_this_day(STORIES).front_page.execute(date(2026, 11, 20), paper=Paper.WHITE)

    assert html == "<html>2026-11-20 white web 3</html>"


async def test_front_page_is_rendered_for_the_requested_medium() -> None:
    html = await make_on_this_day(STORIES).front_page.execute(date(2026, 11, 20), medium=Medium.PDF)

    assert html == "<html>2026-11-20 sepia pdf 3</html>"
