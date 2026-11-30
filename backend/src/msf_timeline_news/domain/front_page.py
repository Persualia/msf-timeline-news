"""Front page of "MSF Times": the news msf.es published on one day of the year, in any year.

Pure layout rules, with no measuring: stories are ranked, each one is assigned to a slot of the
page template that fits how many there are, and the type size of every headline is picked from
its length. The renderer only has to turn the plan into markup.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from msf_timeline_news.domain.advert import Advert, AdvertFormat, choose_advert, next_variant
from msf_timeline_news.domain.news import SITE_TIMEZONE

# Anniversaries worth the best slots: 5, 10, 15... years ago.
ROUND_ANNIVERSARY_YEARS = 5
# A brief column shorter than this looks like a leftover: the strip gives up stories to fill it.
MIN_BRIEFS = 3
# An inside page of the archive ("Hemeroteca") is only worth printing with at least this many
# stories; a smaller overflow is absorbed by the front page (see ``Template.DENSE``).
MIN_ARCHIVE_STORIES = 8
# Stories that fit one inside page.
ARCHIVE_PAGE_SIZE = 12
# Inside pages have room for about this many "units": a story is one, its illustration (photo
# or map) another. Fewer stories on the page means more of them illustrated.
_ARCHIVE_PAGE_UNITS = 13
# The last inside page gives its bottom half to the advert (``AdvertFormat.MEDIA_PAGINA``) when
# it can spare it.
_ADVERT_PAGE_SIZE = ARCHIVE_PAGE_SIZE // 2
_ADVERT_PAGE_UNITS = _ARCHIVE_PAGE_UNITS // 2

# Natural size in pixels of the image styles of msf.es. A photo is always printed whole and at
# its own proportion, so only styles known to be landscape get a frame: the portrait ``wide``
# style (and any unknown one) would not fit any slot at a decent size.
_PHOTO_STYLE = re.compile(r"/styles/([^/]+)/")
_PHOTO_SHAPES = {
    "wide_card_desktop": (756, 472),
    "landscape_media_desktop": (936, 600),
}


@dataclass(frozen=True, slots=True)
class Story:
    """What the front page prints of a news item. msf.es keeps the full text."""

    url: str
    title: str
    subtitle: str | None
    summary: str | None
    published_at: datetime
    image_url: str | None
    countries: tuple[str, ...]
    contexts: tuple[str, ...]
    # Editor-picked related news: the longer the thread, the bigger the story.
    related_count: int = 0

    @property
    def year(self) -> int:
        return self.published_at.astimezone(SITE_TIMEZONE).year

    @property
    def standfirst(self) -> str | None:
        """The subtitle, or the summary when the page has no subtitle."""
        return _clean(self.subtitle) or _clean(self.summary)

    @property
    def body(self) -> str | None:
        """The summary, unless it only repeats the standfirst (as it does in most pages)."""
        subtitle, summary = _clean(self.subtitle), _clean(self.summary)
        if subtitle is None or summary is None:
            return None
        a, b = _comparable(subtitle), _comparable(summary)
        return None if a.startswith(b) or b.startswith(a) else summary

    @property
    def place(self) -> str | None:
        return self.countries[0] if self.countries else None

    @property
    def photo_shape(self) -> tuple[int, int] | None:
        """Width and height of the photo; None when there is none that can be printed whole."""
        match = _PHOTO_STYLE.search(self.image_url or "")
        return _PHOTO_SHAPES.get(match.group(1)) if match else None


# Stray markup that a few source pages carry inside their texts ("<br />").
_MARKUP = re.compile(r"<[^>]{1,40}>")


def _clean(text: str | None) -> str | None:
    return " ".join(_MARKUP.sub(" ", text).split()) or None if text else None


def _comparable(text: str) -> str:
    return text.casefold().rstrip(" .…")


class Template(StrEnum):
    """Page layouts, by number of stories."""

    EMPTY = "empty"  # 0
    POSTER = "poster"  # 1
    DUO = "duo"  # 2-3
    COMPACT = "compact"  # 4-6
    STANDARD = "standard"  # 7-9
    FULL = "full"  # 10-16, and 24 or more (16 on the front page, the rest inside)
    # Too many for FULL, too few to fill an inside page: no strip, and two blocks of briefs.
    DENSE = "dense"  # 17-23

    @classmethod
    def for_stories(cls, count: int) -> "Template":
        if count == 0:
            return cls.EMPTY
        if count == 1:
            return cls.POSTER
        if count <= 3:
            return cls.DUO
        if count <= 6:
            return cls.COMPACT
        if count <= 9:
            return cls.STANDARD
        overflow = count - _front_capacity(cls.FULL)
        return cls.DENSE if 0 < overflow < MIN_ARCHIVE_STORIES else cls.FULL


class Slot(StrEnum):
    LEAD = "lead"
    SECONDARY = "secondary"
    THIRD = "third"
    STRIP = "strip"
    BRIEF = "brief"
    ARCHIVE = "archive"


@dataclass(frozen=True, slots=True)
class _Capacity:
    secondaries: int = 0
    thirds: int = 0
    strip: int = 0
    briefs: int = 0
    # Briefs of the second block, at the foot of the page.
    more_briefs: int = 0

    @property
    def featured(self) -> int:
        """Stories with a headline of their own, lead included."""
        return 1 + self.secondaries + self.thirds + self.strip

    @property
    def front(self) -> int:
        """Stories the front page holds."""
        return self.featured + self.briefs + self.more_briefs


# Every edition prints one advert on its front page, never in the top row. A template lists here
# the advert formats it has room for, each with the slots left for the news. The advert costs the
# front page one story at most, which goes to the briefs or to the inside pages, never off the
# paper. A template with three rows of stories takes the robapáginas only: under a faldón its
# rows would shrink the lead and the page would lose its hierarchy.
_CAPACITIES = {
    # Faldón: the band at the foot of the page, where pages with few stories have room.
    (Template.EMPTY, AdvertFormat.FALDON): _Capacity(),
    (Template.POSTER, AdvertFormat.FALDON): _Capacity(),
    (Template.DUO, AdvertFormat.FALDON): _Capacity(secondaries=2),
    (Template.COMPACT, AdvertFormat.FALDON): _Capacity(secondaries=2, thirds=3),
    # Robapáginas: takes the column of the figures box, which moves down to the strip.
    (Template.STANDARD, AdvertFormat.ROBAPAGINAS): _Capacity(secondaries=2, thirds=3, strip=3),
    # Robapáginas: takes the column of a third, whose story goes to the briefs.
    (Template.FULL, AdvertFormat.ROBAPAGINAS): _Capacity(
        secondaries=2, thirds=2, strip=2, briefs=8
    ),
    (Template.DENSE, AdvertFormat.ROBAPAGINAS): _Capacity(
        secondaries=2, thirds=2, briefs=5, more_briefs=12
    ),
}


def advert_formats(template: Template) -> tuple[AdvertFormat, ...]:
    """Formats of front-page advert the template has room for."""
    return tuple(fmt for tpl, fmt in _CAPACITIES if tpl is template)


def _front_capacity(template: Template) -> int:
    """Stories the template holds, whichever advert it prints (they all hold the same)."""
    return min(_CAPACITIES[template, fmt].front for fmt in advert_formats(template))


# A photo keeps its proportion, so its height follows from the width of the slot; what gives
# way is the text. A slot prints the photo only when its headline is short enough (level at
# most this one) to leave room for some text under it; otherwise the map is the illustration.
# Slots missing here never print a photo: they are too short for one at a decent size.
_PHOTO_MAX_HEADLINE_LEVEL = {
    (Template.DUO, Slot.SECONDARY): 4,
    (Template.COMPACT, Slot.THIRD): 3,
    (Template.STANDARD, Slot.THIRD): 2,
    (Template.FULL, Slot.THIRD): 2,
    (Template.DENSE, Slot.THIRD): 2,
}
# Photos per group of slots, so that the page is not a row of small pictures.
_MAX_PHOTOS = {Slot.SECONDARY: 1, Slot.THIRD: 2}

# Longest headline (in characters) of each type size, largest first; longer ones get the last.
_HEADLINE_STEPS = {
    Slot.LEAD: (40, 65, 95, 130),
    Slot.SECONDARY: (45, 80, 120),
    Slot.THIRD: (50, 85, 125),
    Slot.STRIP: (45, 85),
    Slot.ARCHIVE: (60, 110),
}


@dataclass(frozen=True, slots=True)
class PlacedStory:
    story: Story
    slot: Slot
    years_ago: int
    # 1 is the largest type of the slot.
    headline_level: int = 1
    # Whether the slot prints the story's photo, whole and at its own proportion.
    with_photo: bool = False
    # Inside pages only: whether the story gets an illustration (its photo, else its map).
    illustrated: bool = False

    @property
    def age_label(self) -> str:
        if self.years_ago == 0:
            return "Hoy"
        return "Hace 1 año" if self.years_ago == 1 else f"Hace {self.years_ago} años"


@dataclass(frozen=True, slots=True)
class FrontPage:
    edition_date: date
    template: Template
    advert: Advert
    lead: PlacedStory | None = None
    secondaries: tuple[PlacedStory, ...] = ()
    thirds: tuple[PlacedStory, ...] = ()
    strip: tuple[PlacedStory, ...] = ()
    briefs: tuple[PlacedStory, ...] = ()
    # Second block of briefs, at the foot of a DENSE page.
    more_briefs: tuple[PlacedStory, ...] = ()
    # What does not fit on the front page, one tuple per inside page.
    archive_pages: tuple[tuple[PlacedStory, ...], ...] = ()
    # Half-page advert at the foot of the last inside page, when there are any.
    inside_advert: Advert | None = None

    @property
    def page_count(self) -> int:
        return 1 + len(self.archive_pages)

    @property
    def stories(self) -> tuple[PlacedStory, ...]:
        """Every story in reading order."""
        return (
            *((self.lead,) if self.lead else ()),
            *self.secondaries,
            *self.thirds,
            *self.strip,
            *self.briefs,
            *self.more_briefs,
            *(story for page in self.archive_pages for story in page),
        )


def rank_stories(stories: Iterable[Story], edition_date: date) -> list[Story]:
    """Most prominent first: round anniversary, then photo, thread length and standfirst length.

    Ties keep a stable order (oldest first, then by URL) so an edition never changes.
    """

    def key(story: Story) -> tuple[bool, bool, int, int, datetime, str]:
        years_ago = edition_date.year - story.year
        return (
            not (years_ago > 0 and years_ago % ROUND_ANNIVERSARY_YEARS == 0),
            story.image_url is None,
            -story.related_count,
            -len(story.standfirst or ""),
            story.published_at,
            story.url,
        )

    return sorted(stories, key=key)


def plan_front_page(stories: Sequence[Story], edition_date: date) -> FrontPage:
    """Lays out the stories of ``edition_date`` (same day and month, that year or earlier)."""
    template = Template.for_stories(len(stories))
    advert = choose_advert(edition_date, advert_formats(template))
    if template is Template.EMPTY:
        return FrontPage(edition_date=edition_date, template=template, advert=advert)
    capacity = _CAPACITIES[template, advert.format]
    ranked = rank_stories(stories, edition_date)
    featured = _varied_by_year(ranked, capacity.featured)
    featured_urls = {story.url for story in featured}
    rest = [story for story in ranked if story.url not in featured_urls]

    lead, *others = featured
    secondaries, others = others[: capacity.secondaries], others[capacity.secondaries :]
    thirds, strip = others[: capacity.thirds], others[capacity.thirds :]
    if capacity.briefs and strip:
        while 0 < len(rest) < MIN_BRIEFS and len(strip) > 1:
            rest.insert(0, strip.pop())
    on_front = capacity.briefs + capacity.more_briefs
    briefs, overflow = _newest_first(rest[:on_front]), rest[on_front:]
    archive_pages, inside_advert = _archive_pages(_newest_first(overflow))

    def place(story: Story, slot: Slot, **layout: bool) -> PlacedStory:
        return PlacedStory(
            story=story,
            slot=slot,
            years_ago=edition_date.year - story.year,
            headline_level=_headline_level(story.title, slot),
            **layout,
        )

    def place_group(group: Sequence[Story], slot: Slot) -> tuple[PlacedStory, ...]:
        """Places a group of slots, giving photos to the first stories that can carry one."""
        max_level = _PHOTO_MAX_HEADLINE_LEVEL.get((template, slot), 0)
        placed: list[PlacedStory] = []
        for story in group:
            with_photo = (
                story.photo_shape is not None
                and _headline_level(story.title, slot) <= max_level
                and sum(p.with_photo for p in placed) < _MAX_PHOTOS.get(slot, 0)
            )
            placed.append(place(story, slot, with_photo=with_photo))
        return tuple(placed)

    return FrontPage(
        edition_date=edition_date,
        template=template,
        advert=advert,
        # The lead sizes its photo to the room its headline leaves (see paper.css).
        lead=place(lead, Slot.LEAD, with_photo=lead.photo_shape is not None),
        secondaries=place_group(secondaries, Slot.SECONDARY),
        thirds=place_group(thirds, Slot.THIRD),
        strip=place_group(strip, Slot.STRIP),
        briefs=place_group(briefs[: capacity.briefs], Slot.BRIEF),
        more_briefs=place_group(briefs[capacity.briefs :], Slot.BRIEF),
        archive_pages=tuple(
            tuple(
                place(
                    story,
                    Slot.ARCHIVE,
                    illustrated=illustrated,
                    with_photo=illustrated and story.photo_shape is not None,
                )
                for story, illustrated in _illustrated(page, units)
            )
            for page, units in archive_pages
        ),
        inside_advert=next_variant(advert, AdvertFormat.MEDIA_PAGINA) if inside_advert else None,
    )


def _illustrated(page: Sequence[Story], units: int) -> list[tuple[Story, bool]]:
    """Marks the stories of an inside page that get an illustration: as many as fit in its
    ``units``, the first ones in reading order."""
    illustrations = units - len(page)
    return [(story, index < illustrations) for index, story in enumerate(page)]


def _archive_pages(stories: Sequence[Story]) -> tuple[list[tuple[Sequence[Story], int]], bool]:
    """Splits the overflow into inside pages that are about as full as each other, each with
    the units of illustration it has room for, and tells whether the last page has room for
    the advert.

    The advert never adds a sheet: it takes the bottom half of the last page only when the
    pages the overflow needs anyway can spare it.
    """
    if not stories:
        return [], False
    page_count = -(-len(stories) // ARCHIVE_PAGE_SIZE)
    with_advert = page_count * ARCHIVE_PAGE_SIZE - len(stories) >= _ADVERT_PAGE_SIZE
    capacities = [ARCHIVE_PAGE_SIZE] * page_count
    units = [_ARCHIVE_PAGE_UNITS] * page_count
    if with_advert:
        capacities[-1], units[-1] = _ADVERT_PAGE_SIZE, _ADVERT_PAGE_UNITS
    # Shares proportional to the room of each page; what is left over goes to the first pages.
    sizes = [capacity * len(stories) // sum(capacities) for capacity in capacities]
    for index in range(len(stories) - sum(sizes)):
        sizes[index] += 1
    starts = [sum(sizes[:index]) for index in range(page_count)]
    pages = [
        (stories[start : start + size], page_units)
        for start, size, page_units in zip(starts, sizes, units, strict=True)
    ]
    return pages, with_advert


def _varied_by_year(ranked: Sequence[Story], count: int) -> list[Story]:
    """The ``count`` best stories, passing over years already picked while others remain."""
    picked: list[Story] = []
    remaining = list(ranked)
    years_in_round: set[int] = set()
    while remaining and len(picked) < count:
        story = next((s for s in remaining if s.year not in years_in_round), None)
        if story is None:
            years_in_round.clear()
            continue
        picked.append(story)
        remaining.remove(story)
        years_in_round.add(story.year)
    return picked


def _newest_first(stories: Iterable[Story]) -> list[Story]:
    return sorted(stories, key=lambda s: (-s.year, s.published_at, s.url))


def _headline_level(title: str, slot: Slot) -> int:
    steps = _HEADLINE_STEPS.get(slot, ())
    return next(
        (level for level, limit in enumerate(steps, 1) if len(title) <= limit), 1 + len(steps)
    )
