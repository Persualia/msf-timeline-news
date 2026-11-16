"""Parses msf.es news pages (Drupal) into NewsArticle metadata using Scrapling's Selector.

Most metadata comes from two machine-readable sources the site embeds in every news page,
because the visible markup is less stable:

- the JSON-LD ``NewsArticle`` item: headline, datePublished, representative image;
- the analytics object ``var dataLayer_tags = {...};``: country, context and medical activity.

The rest is read from the ``article.node-detail`` markup: subtitle, byline, keywords, hero
image and the related-news lists among the body components.
"""

import json
from collections.abc import Iterator
from datetime import datetime
from typing import Any
from urllib.parse import urljoin

from scrapling.parser import Selector

from msf_timeline_news.domain.news import (
    Author,
    NewsArticle,
    NewsParseError,
    RelatedNews,
    RelatedNewsSource,
    Tag,
)

_DATALAYER_MARKER = "var dataLayer_tags"
_NOT_AVAILABLE = "N/D"
_COMPONENTS = ".node-detail__components-content > .paragraph--type--"
_RELATED_LISTS = {
    RelatedNewsSource.MANUAL: f"{_COMPONENTS}manual-list",
    RelatedNewsSource.AUTOMATIC: f"{_COMPONENTS}automatic-list",
}


class ScraplingNewsPageParser:
    def parse(self, *, url: str, html: str) -> NewsArticle:
        page = Selector(html, url=url)
        json_ld = _find_json_ld_article(page)
        if json_ld is None:
            # Only hub/landing pages lack it, and they show no publication date either, so
            # they cannot be placed on a timeline: they are rejected rather than guessed.
            raise NewsParseError(f"{url}: no JSON-LD NewsArticle found, not a news article")
        title = _clean(json_ld.get("headline"))
        if title is None:
            raise NewsParseError(f"{url}: missing headline in JSON-LD NewsArticle")
        tags = _read_datalayer_tags(page)
        node = page.css("article.node-detail").first or page

        return NewsArticle(
            url=url,
            title=title,
            subtitle=_text(node.css(".node-detail__subtitle").first),
            published_at=_parse_published_at(json_ld.get("datePublished"), url=url),
            summary=_clean(page.css('meta[name="description"]::attr(content)').get()),
            # The JSON-LD image is a card-sized crop; the hero is a 900x215 banner strip.
            image_url=(
                _first_image_url(json_ld.get("image")) or _hero_image_url(node, base_url=url)
            ),
            authors=_authors(node, base_url=url),
            tags=_tags(node, base_url=url),
            countries=_split_tag(tags.get("pais_puesto")),
            contexts=_split_tag(tags.get("contexto")),
            medical_activities=_split_tag(tags.get("actividad_medica")),
            related_news=_related_news(node, base_url=url),
        )


def _find_json_ld_article(page: Selector) -> dict[str, Any] | None:
    for raw in page.css('script[type="application/ld+json"]::text').getall():
        try:
            data = json.loads(str(raw))
        except json.JSONDecodeError:
            continue
        for item in _json_ld_items(data):
            if item.get("@type") == "NewsArticle":
                return item
    return None


def _json_ld_items(data: Any) -> Iterator[dict[str, Any]]:
    if isinstance(data, list):
        for entry in data:
            yield from _json_ld_items(entry)
    elif isinstance(data, dict):
        if "@graph" in data:
            yield from _json_ld_items(data["@graph"])
        else:
            yield data


def _read_datalayer_tags(page: Selector) -> dict[str, Any]:
    """Decodes the object literal with a JSON decoder so escapes like ``N\\/D`` are resolved."""
    script = page.xpath(f"//script[contains(text(), '{_DATALAYER_MARKER}')]/text()").get()
    if script is None:
        return {}
    text = str(script)
    start = text.find("{", text.find(_DATALAYER_MARKER))
    if start == -1:
        return {}
    try:
        tags, _ = json.JSONDecoder().raw_decode(text, start)
    except json.JSONDecodeError:
        return {}
    return tags if isinstance(tags, dict) else {}


def _parse_published_at(value: Any, *, url: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise NewsParseError(f"{url}: missing datePublished in JSON-LD NewsArticle")
    try:
        # Python >= 3.11 accepts the "+0100" offset (no colon) that the site emits.
        published_at = datetime.fromisoformat(value.strip())
    except ValueError as exc:
        raise NewsParseError(f"{url}: invalid datePublished {value!r}") from exc
    if published_at.tzinfo is None:
        raise NewsParseError(f"{url}: datePublished {value!r} has no timezone")
    return published_at


def _hero_image_url(node: Selector, *, base_url: str) -> str | None:
    """The banner image some pages show above the title (the first slide if it rotates)."""
    return _absolute(node.css(".hero img::attr(src)").get(), base_url)


def _first_image_url(image: Any) -> str | None:
    """schema.org allows the image as a URL, an ImageObject or a list of either."""
    if isinstance(image, list):
        return next((u for u in map(_first_image_url, image) if u), None)
    if isinstance(image, dict):
        return _first_image_url(image.get("url"))
    return _clean(image)


def _split_tag(value: Any) -> tuple[str, ...]:
    if not isinstance(value, str):
        return ()
    parts = (part.strip() for part in value.split(","))
    return tuple(part for part in parts if part and part != _NOT_AVAILABLE)


def _authors(node: Selector, *, base_url: str) -> tuple[Author, ...]:
    byline = node.css(".node-detail__author").first
    if byline is None:
        return ()
    links = byline.css("a")
    authors = (
        [Author(_text(link) or "", _absolute(link.attrib.get("href"), base_url)) for link in links]
        if links
        else [Author(_text(byline) or "", None)]
    )
    return tuple(dict.fromkeys(author for author in authors if author.name))


def _tags(node: Selector, *, base_url: str) -> tuple[Tag, ...]:
    tags: dict[str, Tag] = {}
    for link in node.css(".tags a[href]"):
        name, url = _text(link), _absolute(link.attrib.get("href"), base_url)
        if name and url:
            # The site repeats some keywords within a page.
            tags.setdefault(url, Tag(name=name, url=url))
    return tuple(tags.values())


def _related_news(node: Selector, *, base_url: str) -> tuple[RelatedNews, ...]:
    related: dict[RelatedNews, None] = {}
    for source, selector in _RELATED_LISTS.items():
        for href in node.css(f"{selector} a::attr(href)").getall():
            url = _absolute(str(href), base_url)
            if url is not None and not str(href).startswith(("#", "?")):
                related[RelatedNews(url=url, source=source)] = None
    return tuple(related)


def _absolute(href: Any, base_url: str) -> str | None:
    cleaned = _clean(href)
    if cleaned is None or cleaned.startswith(("javascript:", "data:")):
        return None
    return urljoin(base_url, cleaned)


def _text(element: Selector | None) -> str | None:
    """Visible text with whitespace collapsed; inline markup does not add spaces."""
    if element is None:
        return None
    return _clean(" ".join(str(element.get_all_text(separator="")).split()))


def _clean(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    return value.strip() or None
