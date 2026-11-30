from datetime import UTC, date, datetime, timedelta

import pytest

from msf_timeline_news.domain.advert import ADVERT_COPIES, Advert, AdvertFormat, choose_advert
from msf_timeline_news.domain.front_page import (
    ARCHIVE_PAGE_SIZE,
    MIN_ARCHIVE_STORIES,
    MIN_BRIEFS,
    Slot,
    Story,
    Template,
    advert_formats,
    plan_front_page,
    rank_stories,
)
from tests.fakes import make_story

EDITION = date(2026, 11, 20)
IMAGE = "https://www.msf.es/sites/default/files/styles/wide_card_desktop/public/photo.jpg"


def stories(count: int, *, first_year: int = 2005) -> list[Story]:
    """``count`` plain stories, two per year."""
    return [make_story(f"s{i:02d}", first_year + i // 2) for i in range(count)]


def slugs(items: object) -> list[str]:
    assert isinstance(items, (list, tuple))
    return [item.story.url.rsplit("/", 1)[-1] for item in items]


# --- Story -------------------------------------------------------------------------------------


def test_story_year_follows_the_site_timezone() -> None:
    story = make_story("a", 2020, published_at=datetime(2020, 12, 31, 23, 30, tzinfo=UTC))

    assert story.year == 2021


@pytest.mark.parametrize(
    ("subtitle", "summary", "standfirst", "body"),
    [
        ("Entradilla.", "Texto distinto.", "Entradilla.", "Texto distinto."),
        ("Lo mismo.", "Lo mismo.", "Lo mismo.", None),
        ("Lo  mismo", " lo mismo. ", "Lo mismo", None),
        ("Empieza igual. Y sigue.", "Empieza igual.", "Empieza igual. Y sigue.", None),
        (None, "Solo resumen.", "Solo resumen.", None),
        ("Solo entradilla.", None, "Solo entradilla.", None),
        (None, None, None, None),
    ],
)
def test_story_body_is_the_summary_only_when_it_adds_to_the_standfirst(
    subtitle: str | None, summary: str | None, standfirst: str | None, body: str | None
) -> None:
    story = make_story("a", 2020, subtitle=subtitle, summary=summary)

    assert (story.standfirst, story.body) == (standfirst, body)


# --- Ranking -----------------------------------------------------------------------------------


def test_ranking_prefers_round_anniversaries_then_photo_thread_and_standfirst() -> None:
    ranked = rank_stories(
        [
            make_story("plain", 2019),
            make_story("long-standfirst", 2019, subtitle="Una entradilla larga."),
            make_story("thread", 2019, related_count=3),
            make_story("photo", 2019, image_url=IMAGE),
            make_story("ten-years", 2016),
        ],
        EDITION,
    )

    assert [s.url.rsplit("/", 1)[-1] for s in ranked] == [
        "ten-years",
        "photo",
        "thread",
        "long-standfirst",
        "plain",
    ]


def test_same_year_is_not_a_round_anniversary() -> None:
    ranked = rank_stories(
        [make_story("today", 2026), make_story("photo", 2025, image_url=IMAGE)], EDITION
    )

    assert ranked[0].image_url == IMAGE


def test_ranking_ties_are_stable_oldest_first_then_by_url() -> None:
    items = [make_story("b", 2019), make_story("a", 2019), make_story("c", 2018)]

    assert rank_stories(items, EDITION) == rank_stories(list(reversed(items)), EDITION)
    assert [s.url[-1] for s in rank_stories(items, EDITION)] == ["c", "a", "b"]


# --- Plan --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("count", "template", "secondaries", "thirds", "strip", "briefs", "more_briefs", "archive"),
    [
        (0, Template.EMPTY, 0, 0, 0, 0, 0, 0),
        (1, Template.POSTER, 0, 0, 0, 0, 0, 0),
        (2, Template.DUO, 1, 0, 0, 0, 0, 0),
        (3, Template.DUO, 2, 0, 0, 0, 0, 0),
        (4, Template.COMPACT, 2, 1, 0, 0, 0, 0),
        (6, Template.COMPACT, 2, 3, 0, 0, 0, 0),
        (7, Template.STANDARD, 2, 3, 1, 0, 0, 0),
        (9, Template.STANDARD, 2, 3, 3, 0, 0, 0),
        # The robapáginas takes the column of a third, whose story goes to the briefs.
        (10, Template.FULL, 2, 2, 2, 3, 0, 0),
        (11, Template.FULL, 2, 2, 2, 4, 0, 0),
        (15, Template.FULL, 2, 2, 2, 8, 0, 0),
        # Too few left over for an inside page: the front page absorbs them as briefs.
        (16, Template.DENSE, 2, 2, 0, 5, 6, 0),
        (22, Template.DENSE, 2, 2, 0, 5, 12, 0),
        # Enough to fill an inside page.
        (23, Template.FULL, 2, 2, 2, 8, 0, 8),
        (27, Template.FULL, 2, 2, 2, 8, 0, 12),
    ],
)
def test_plan_fills_the_slots_of_the_template_for_the_number_of_stories(
    count: int,
    template: Template,
    secondaries: int,
    thirds: int,
    strip: int,
    briefs: int,
    more_briefs: int,
    archive: int,
) -> None:
    page = plan_front_page(stories(count), EDITION)

    assert page.template is template
    assert (page.lead is not None) == (count > 0)
    assert (
        len(page.secondaries),
        len(page.thirds),
        len(page.strip),
        len(page.briefs),
        len(page.more_briefs),
    ) == (secondaries, thirds, strip, briefs, more_briefs)
    assert sum(len(p) for p in page.archive_pages) == archive
    # Every story is printed exactly once.
    assert sorted(slugs(page.stories)) == sorted(f"s{i:02d}" for i in range(count))


@pytest.mark.parametrize("count", range(60))
def test_inside_pages_are_never_nearly_empty(count: int) -> None:
    page = plan_front_page(stories(count, first_year=1960), EDITION)

    # The page with the advert has half the room.
    pages = [len(p) for p in page.archive_pages]
    if page.inside_advert:
        pages[-1] *= 2
    assert all(MIN_ARCHIVE_STORIES // 2 < size <= ARCHIVE_PAGE_SIZE for size in pages)
    assert len(page.stories) == count


def test_plan_does_not_depend_on_the_order_of_the_input() -> None:
    items = stories(20)

    assert plan_front_page(items, EDITION) == plan_front_page(list(reversed(items)), EDITION)


def test_overflow_is_split_into_inside_pages_of_similar_length() -> None:
    page = plan_front_page(stories(15 + ARCHIVE_PAGE_SIZE + 8, first_year=1990), EDITION)

    assert [len(p) for p in page.archive_pages] == [10, 10]
    assert page.page_count == 3
    assert {p.slot for pages in page.archive_pages for p in pages} == {Slot.ARCHIVE}


def test_inside_page_illustrates_more_stories_the_fewer_it_has() -> None:
    def illustrated(count: int) -> list[bool]:
        items = [make_story(f"s{i:02d}", 1990 + i, image_url=IMAGE) for i in range(15 + count)]
        (page,) = plan_front_page(items, EDITION).archive_pages
        assert [p.with_photo for p in page] == [p.illustrated for p in page]
        return [p.illustrated for p in page]

    assert illustrated(8) == [True] * 5 + [False] * 3
    assert illustrated(12) == [True] + [False] * 11


def test_featured_slots_spread_over_different_years() -> None:
    # 2016 holds the four best stories; the other years must still reach the top of the page.
    items = [make_story(f"x{i}", 2016, image_url=IMAGE) for i in range(4)]
    items += [make_story("y2019", 2019), make_story("y2020", 2020), make_story("y2022", 2022)]

    page = plan_front_page(items, EDITION)

    assert page.lead is not None
    top = [page.lead, *page.secondaries, *page.thirds[:1]]
    assert [p.story.year for p in top] == [2016, 2019, 2020, 2022]


def test_briefs_and_archive_are_listed_newest_first() -> None:
    page = plan_front_page(stories(28), EDITION)

    dense = plan_front_page(stories(20), EDITION)
    for group in (page.briefs, page.archive_pages[0], (*dense.briefs, *dense.more_briefs)):
        years = [p.story.year for p in group]
        assert years == sorted(years, reverse=True)


def test_placed_stories_carry_their_age() -> None:
    page = plan_front_page(
        [make_story("a", 2026), make_story("b", 2025), make_story("c", 2016)], EDITION
    )

    labels = {p.story.year: (p.years_ago, p.age_label) for p in page.stories}
    assert labels == {2026: (0, "Hoy"), 2025: (1, "Hace 1 año"), 2016: (10, "Hace 10 años")}


@pytest.mark.parametrize(
    ("length", "level"), [(30, 1), (40, 1), (41, 2), (95, 3), (130, 4), (183, 5)]
)
def test_lead_headline_gets_smaller_type_as_it_gets_longer(length: int, level: int) -> None:
    page = plan_front_page([make_story("a", 2016, title="x" * length)], EDITION)

    assert page.lead is not None
    assert page.lead.headline_level == level


# --- Photos ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("image_url", "shape"),
    [
        (IMAGE, (756, 472)),
        (
            "https://www.msf.es/sites/default/files/styles/landscape_media_desktop/public/a.webp",
            (936, 600),
        ),
        # Portrait style: it would not fit any slot whole at a decent size.
        ("https://www.msf.es/sites/default/files/styles/wide/public/a.webp", None),
        ("https://www.msf.es/sites/default/files/styles/unknown/public/a.jpg", None),
        ("https://www.msf.es/sites/default/files/a.jpg", None),
        (None, None),
    ],
)
def test_only_photos_of_known_landscape_styles_can_be_printed(
    image_url: str | None, shape: tuple[int, int] | None
) -> None:
    assert make_story("a", 2016, image_url=image_url).photo_shape == shape


NOT_ROUND_YEARS = (2012, 2013, 2014, 2015, 2017, 2018, 2019, 2020, 2022, 2023)


def test_lead_without_printable_photo_goes_without_it() -> None:
    items = [make_story(f"s{year}", year, image_url=IMAGE) for year in NOT_ROUND_YEARS]
    items.append(make_story("no-image", 2016))  # round anniversary: it leads the page

    page = plan_front_page(items, EDITION)

    assert page.lead is not None
    assert page.lead.story.image_url is None
    assert not page.lead.with_photo


def test_dense_pages_print_photos_only_in_the_lead_and_two_thirds() -> None:
    # A standard page: the only one with three thirds.
    items = [make_story(f"s{year}", year, image_url=IMAGE) for year in NOT_ROUND_YEARS[:9]]

    page = plan_front_page(items, EDITION)

    assert page.lead is not None
    assert page.lead.with_photo
    # The rail is too short for a photo at its own proportion plus two stories.
    assert [p.with_photo for p in page.secondaries] == [False, False]
    assert [p.with_photo for p in page.thirds] == [True, True, False]
    assert not any(p.with_photo for p in (*page.strip, *page.briefs))


def test_third_with_a_long_headline_gives_up_its_photo() -> None:
    long_title = "x" * 120
    items = [make_story(f"s{year}", year, image_url=IMAGE) for year in NOT_ROUND_YEARS[:3]]
    items += [
        make_story(f"s{year}", year, image_url=IMAGE, title=long_title)
        for year in NOT_ROUND_YEARS[3:5]
    ]
    items += [make_story(f"s{year}", year, image_url=IMAGE) for year in NOT_ROUND_YEARS[5:9]]

    page = plan_front_page(items, EDITION)

    assert [(len(p.story.title) > 100, p.with_photo) for p in page.thirds] == [
        (True, False),
        (True, False),
        (False, True),
    ]


def test_only_the_first_secondary_of_a_page_with_few_stories_gets_a_photo() -> None:
    items = [make_story(f"s{year}", year, image_url=IMAGE) for year in NOT_ROUND_YEARS[:3]]

    page = plan_front_page(items, EDITION)

    assert page.template is Template.DUO
    assert [p.with_photo for p in page.secondaries] == [True, False]


# --- Advert ------------------------------------------------------------------------------------

DATES = [date(2026, 1, 1) + timedelta(days=offset) for offset in range(0, 366, 7)]


@pytest.mark.parametrize("count", [*range(30), 35, 40, 47, 60])
def test_every_edition_prints_an_advert_its_template_has_room_for(count: int) -> None:
    for day in DATES:
        page = plan_front_page(stories(count, first_year=1960), day)

        assert page.advert.format in advert_formats(page.template)
        assert 1 <= page.advert.variant <= len(ADVERT_COPIES)
        # The advert never costs a story.
        assert sorted(slugs(page.stories)) == sorted(f"s{i:02d}" for i in range(count))


@pytest.mark.parametrize(
    ("template", "formats"),
    [
        (Template.EMPTY, {AdvertFormat.FALDON}),
        (Template.POSTER, {AdvertFormat.FALDON}),
        (Template.DUO, {AdvertFormat.FALDON}),
        (Template.COMPACT, {AdvertFormat.FALDON}),
        (Template.STANDARD, {AdvertFormat.ROBAPAGINAS}),
        (Template.FULL, {AdvertFormat.ROBAPAGINAS}),
        (Template.DENSE, {AdvertFormat.ROBAPAGINAS}),
    ],
)
def test_each_template_has_room_for_its_advert_formats(
    template: Template, formats: set[AdvertFormat]
) -> None:
    assert set(advert_formats(template)) == formats


def test_the_half_page_advert_is_never_printed_on_the_front_page() -> None:
    assert AdvertFormat.MEDIA_PAGINA not in {
        fmt for template in Template for fmt in advert_formats(template)
    }


def test_advert_depends_only_on_the_edition_date() -> None:
    first = plan_front_page(stories(12), EDITION).advert

    assert plan_front_page(list(reversed(stories(12))), EDITION).advert == first
    assert choose_advert(EDITION, advert_formats(Template.FULL)) == first


def test_adverts_vary_from_day_to_day_over_every_format_and_variant() -> None:
    adverts = {choose_advert(day, advert_formats(Template.FULL)) for day in DATES}

    assert {advert.format for advert in adverts} == set(advert_formats(Template.FULL))
    assert {advert.variant for advert in adverts} == set(range(1, len(ADVERT_COPIES) + 1))


# Stories each template held on its front page before it printed an advert.
FRONT_WITHOUT_ADVERT = {Template.FULL: 16, Template.DENSE: 23}


@pytest.mark.parametrize("count", range(40))
def test_the_advert_costs_the_front_page_one_story_at_most(count: int) -> None:
    for day in DATES:
        page = plan_front_page(stories(count, first_year=1960), day)
        inside = sum(len(p) for p in page.archive_pages)

        assert count - inside >= min(count, FRONT_WITHOUT_ADVERT.get(page.template, count) - 1)


@pytest.mark.parametrize("count", range(40))
def test_the_template_of_an_edition_does_not_depend_on_its_date(count: int) -> None:
    assert len({plan_front_page(stories(count), day).template for day in DATES}) == 1


def test_robapaginas_sends_a_third_to_the_briefs() -> None:
    page = plan_front_page(stories(15), EDITION)

    assert page.advert.format is AdvertFormat.ROBAPAGINAS
    assert (len(page.thirds), len(page.strip), len(page.briefs)) == (2, 2, 8)


@pytest.mark.parametrize("count", range(10, 16))
def test_full_page_never_prints_a_column_of_briefs_that_looks_like_a_leftover(count: int) -> None:
    page = plan_front_page(stories(count), EDITION)

    assert len(page.briefs) >= MIN_BRIEFS


def test_standard_page_keeps_all_its_stories_beside_the_robapaginas() -> None:
    page = plan_front_page(stories(9), EDITION)

    assert page.advert.format is AdvertFormat.ROBAPAGINAS
    assert (len(page.thirds), len(page.strip)) == (3, 3)


def test_last_inside_page_gives_its_bottom_half_to_a_second_advert() -> None:
    page = plan_front_page(stories(15 + 13, first_year=1990), EDITION)

    assert [len(p) for p in page.archive_pages] == [9, 4]
    assert page.inside_advert is not None
    assert page.inside_advert.format is AdvertFormat.MEDIA_PAGINA
    assert page.inside_advert.variant != page.advert.variant
    # The bottom half has room for fewer illustrations.
    assert [p.illustrated for p in page.archive_pages[-1]] == [True, True, False, False]


@pytest.mark.parametrize("overflow", [8, 12, 20])
def test_inside_advert_never_adds_a_page(overflow: int) -> None:
    page = plan_front_page(stories(15 + overflow, first_year=1990), EDITION)

    assert page.inside_advert is None
    assert page.page_count == 1 + -(-overflow // ARCHIVE_PAGE_SIZE)


def test_edition_without_news_prints_the_faldon() -> None:
    page = plan_front_page([], EDITION)

    assert page.advert.format is AdvertFormat.FALDON
    assert page.inside_advert is None


@pytest.mark.parametrize(("variant", "fee"), [(1, None), (4, None), (5, 12), (6, 16), (7, 21)])
def test_fee_variants_quote_a_monthly_fee(variant: int, fee: int | None) -> None:
    copy = Advert(AdvertFormat.FALDON, variant).copy

    assert (copy.fee.euros if copy.fee else None) == fee
    assert copy.headline


def test_advert_names_its_format_and_variant() -> None:
    assert Advert(AdvertFormat.MEDIA_PAGINA, 5).content_id == "media_pagina-v5"
