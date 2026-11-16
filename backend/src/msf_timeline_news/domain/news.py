from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

NEWS_URL_PREFIX = "https://www.msf.es/noticia/"
# Calendar dates (months, years, date filters) are those of the site's audience.
SITE_TIMEZONE = ZoneInfo("Europe/Madrid")

# Posts of "El blog solidario" (2010-2013) are short teasers that link to the full text on
# 20minutos.es; the site files them all under this topic.
BLOG_TAG_URL = "https://www.msf.es/tema/blog-solidario"
BLOG_TAG_SLUG = "blog-solidario"

# Keywords that name a place but never appear as a country/location in the analytics data, so
# the name rule in ``TagKind`` cannot detect them. Reviewed by hand over the 320 keywords.
EXTRA_PLACE_TAGS = frozenset({"Gaza", "Cisjordania", "Darién"})


def news_slug(url: str) -> str:
    """Public identifier of a news item: its URL path after ``/noticia/``."""
    return url.removeprefix(NEWS_URL_PREFIX).strip("/")


def news_url(slug: str) -> str:
    return NEWS_URL_PREFIX + slug


class TagKind(StrEnum):
    """What a keyword is about. The site mixes all three kinds in one list of keywords.

    Rule: a keyword named like a country/location of the analytics data (``pais_puesto``,
    which includes regions such as "Mediterráneo") or listed in ``EXTRA_PLACE_TAGS`` is a
    place; one named like a context (``contexto``) is a context; anything else (campaigns,
    series, events, diseases outside the context list) is a topic.
    """

    PLACE = "place"
    CONTEXT = "context"
    TOPIC = "topic"


@dataclass(frozen=True, slots=True)
class Author:
    """A byline entry. One entry may name several people ("A y B"), as the source does."""

    name: str
    url: str | None


@dataclass(frozen=True, slots=True)
class Tag:
    """A topic keyword. The URL is the identity: a few names are shared by two topics."""

    name: str
    url: str

    @property
    def slug(self) -> str:
        """``/tema/<slug>`` keeps its slug; ``/taxonomy/term/<n>`` becomes ``term-<n>``."""
        path = urlsplit(self.url).path.strip("/")
        if path.startswith("taxonomy/term/"):
            return "term-" + path.removeprefix("taxonomy/term/")
        return path.rsplit("/", 1)[-1]


class RelatedNewsSource(StrEnum):
    # Picked by the editor for this article.
    MANUAL = "manual"
    # Latest items of a topic, computed by the site when the page was downloaded.
    AUTOMATIC = "automatic"


@dataclass(frozen=True, slots=True)
class RelatedNews:
    url: str
    source: RelatedNewsSource


@dataclass(frozen=True, slots=True)
class NewsArticle:
    """A single MSF news item, as published on msf.es.

    Only metadata: the timeline shows cards and links to msf.es to read the full story.
    """

    url: str
    title: str
    subtitle: str | None
    published_at: datetime
    summary: str | None
    # Card image: the page's representative image, else its hero banner when it has one.
    image_url: str | None
    authors: tuple[Author, ...]
    tags: tuple[Tag, ...]
    # Empty when the source marks the field as "N/D" (not available).
    countries: tuple[str, ...]
    contexts: tuple[str, ...]
    medical_activities: tuple[str, ...]
    related_news: tuple[RelatedNews, ...]

    @property
    def is_blog_post(self) -> bool:
        return any(tag.url == BLOG_TAG_URL for tag in self.tags)

    @property
    def slug(self) -> str:
        return news_slug(self.url)


class NewsParseError(ValueError):
    """The page does not contain the minimum data needed to build a NewsArticle."""
