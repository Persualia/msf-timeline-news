from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

# Posts of "El blog solidario" (2010-2013) are short teasers that link to the full text on
# 20minutos.es; the site files them all under this topic.
BLOG_TAG_URL = "https://www.msf.es/tema/blog-solidario"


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


class NewsParseError(ValueError):
    """The page does not contain the minimum data needed to build a NewsArticle."""
