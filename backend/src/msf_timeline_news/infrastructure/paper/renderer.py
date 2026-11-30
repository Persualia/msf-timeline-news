"""FrontPageRenderer with Jinja2: one self-contained HTML document per edition.

Styles, fonts (woff2 as base64), the paper texture and the locator maps (inline SVG) are embedded,
so the document can be handed to a headless Chromium (Gotenberg) as a single ``index.html``. The
only remote resources are the photos, which stay on msf.es and may fail without breaking the page.

Many editions served side by side can share the heavy part instead: with ``assets_url`` the
stylesheet, the fonts and the texture are linked from there (see ``asset_files``), and only the
locator maps stay inline.
"""

import json
from base64 import b64encode
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from importlib.resources.abc import Traversable
from typing import Any
from urllib.parse import quote

from jinja2 import Environment, PackageLoader, StrictUndefined
from markupsafe import Markup

from msf_timeline_news.application.on_this_day import Edition, Medium, Paper
from msf_timeline_news.domain.advert import CALL_TO_ACTION, Advert
from msf_timeline_news.domain.front_page import PlacedStory
from msf_timeline_news.infrastructure.paper.advert_links import AdvertTracking

_PACKAGE = "msf_timeline_news.infrastructure.paper"
# Shared files of documents rendered with ``assets_url``, by path under it.
_FONTS_CSS = "fonts.css"
_PAPER_CSS = "paper.css"
_GRAIN = "paper-grain.png"
# Only photos served by the source site are printed; anything else is dropped.
_PHOTO_URL_PREFIX = "https://www.msf.es/"
# Characters that can stay verbatim inside a CSS ``url('...')``: no quotes, parentheses,
# backslashes nor whitespace survive the quoting.
_URL_SAFE = ":/?&=%#+,;@~!$*-._"
# Contexts printed above a headline.
_MAX_KICKER_CONTEXTS = 2
_EN_DASH = "\N{EN DASH}"
# Longest advert headline (characters) of each type size, largest first; like a story's.
_ADVERT_HEADLINE_STEPS = (40, 65)

_WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MONTHS = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def day_and_month(day: date) -> str:
    return f"{day.day} de {_MONTHS[day.month - 1]}"


def long_date(day: date) -> str:
    return f"{_WEEKDAYS[day.weekday()]}, {day_and_month(day)} de {day.year}"


def plural(count: int, singular: str, plural_form: str) -> str:
    return f"{count} {singular if count == 1 else plural_form}"


@dataclass(frozen=True, slots=True)
class LocatorMap:
    """Path data of an orthographic globe centred on a place (see tools/paper-assets)."""

    land: str
    graticule: str
    # None for regions without borders of their own.
    country: str | None
    # A ring around the centre, for regions and for countries too small to spot.
    marker: bool


class JinjaFrontPageRenderer:
    def __init__(
        self, *, tracking: AdvertTracking | None = None, assets_url: str | None = None
    ) -> None:
        """``assets_url``: where the files of ``asset_files`` are served (a URL ending in "/",
        relative ones included); None embeds them in every document."""
        self._tracking = tracking or AdvertTracking()
        self._assets = files(_PACKAGE) / "assets"
        # Each stylesheet is either embedded (Markup) or linked (its URL).
        self._fonts: Markup | str
        self._css: Markup | str
        self._grain: str | None
        if assets_url is None:
            self._fonts = Markup(_font_faces(self._assets / "fonts", _embedded_font))
            self._css = Markup(_stylesheet().read_text("utf-8"))
            self._grain = _data_uri(self._assets / "paper-grain.png", "image/png")
        else:
            self._fonts = f"{assets_url}{_FONTS_CSS}"
            self._css = f"{assets_url}{_PAPER_CSS}"
            # Declared in the shared stylesheet itself (see asset_files).
            self._grain = None
        atlas = json.loads((self._assets / "locator-maps.json").read_text("utf-8"))
        self._map_view: int = atlas["view"]
        self._map_radius: int = atlas["radius"]
        self._maps = {
            name: LocatorMap(
                land=entry["land"],
                graticule=entry["graticule"],
                country=entry.get("country"),
                marker=entry["marker"],
            )
            for name, entry in atlas["maps"].items()
        }
        environment = Environment(
            loader=PackageLoader(_PACKAGE, "templates"),
            autoescape=True,
            undefined=StrictUndefined,
            trim_blocks=True,
            lstrip_blocks=True,
        )
        environment.globals.update(day_and_month=day_and_month, plural=plural)
        self._template = environment.get_template("front_page.html.j2")

    def asset_files(self) -> dict[str, bytes]:
        """The shared files that documents rendered with ``assets_url`` link, by path under it."""
        fonts = self._assets / "fonts"
        faces = json.loads((fonts / "fonts.json").read_text("utf-8"))
        return {
            _FONTS_CSS: _font_faces(fonts, lambda _, file: f"fonts/{file}").encode(),
            **{f"fonts/{face['file']}": (fonts / face["file"]).read_bytes() for face in faces},
            "fonts/LICENSES.txt": (fonts / "LICENSES.txt").read_bytes(),
            # The texture is declared next to the rules that use it: a relative url() in a custom
            # property resolves against the stylesheet of the var() that substitutes it.
            _PAPER_CSS: _stylesheet().read_bytes()
            + f'\n.paper-sepia {{\n  --grain: url("{_GRAIN}");\n}}\n'.encode(),
            _GRAIN: (self._assets / "paper-grain.png").read_bytes(),
        }

    def render(self, edition: Edition, *, paper: Paper, medium: Medium = Medium.WEB) -> str:
        return self._template.render(self._context(edition, paper, medium)).lstrip()

    def _context(self, edition: Edition, paper: Paper, medium: Medium) -> Mapping[str, Any]:
        day, page = edition.date, edition.front_page
        first_year = min(edition.archive_first_year or day.year, day.year)
        counts = {item.year: item.count for item in edition.year_counts}
        return {
            "paper": paper.value,
            "embedded": isinstance(self._css, Markup),
            "fonts_css": self._fonts,
            "css": self._css,
            "grain": self._grain if paper is Paper.SEPIA else None,
            "map_view": self._map_view,
            "map_radius": self._map_radius,
            "edition": edition,
            "page": page,
            "day": day,
            "long_date": long_date(day),
            "issue_number": day.timetuple().tm_yday,
            "archive_years": f"{first_year}{_EN_DASH}{day.year}",
            "story_years": _year_range(sorted(counts)),
            # One bar per year of the archive up to the edition, years without news included.
            "bars": [
                {"year": year, "count": counts.get(year, 0)}
                for year in range(min([first_year, *counts]), day.year + 1)
            ],
            "max_count": max(counts.values(), default=0),
            "view": self._view,
            "advert_view": lambda advert: self._advert_view(advert, medium),
            "advert_address": self._tracking.display_url,
            "call_to_action": CALL_TO_ACTION,
        }

    def _view(self, placed: PlacedStory) -> Mapping[str, Any]:
        """What the template needs of a story beyond the plan: its map, photo and labels."""
        story = placed.story
        return {
            "kicker": " · ".join(story.contexts[:_MAX_KICKER_CONTEXTS]),
            "map": self._maps.get(story.place) if story.place else None,
            "photo_url": _photo_url(story.image_url) if placed.with_photo else None,
            # Width / height of the photo: its frame always has this proportion.
            "photo_shape": story.photo_shape,
        }

    def _advert_view(self, advert: Advert, medium: Medium) -> Mapping[str, Any]:
        length = len(advert.copy.headline)
        return {
            "url": self._tracking.url_for(advert, medium),
            "level": 1 + sum(length > limit for limit in _ADVERT_HEADLINE_STEPS),
        }


def _year_range(years: list[int]) -> str:
    if not years:
        return ""
    return str(years[0]) if years[0] == years[-1] else f"{years[0]}{_EN_DASH}{years[-1]}"


def _photo_url(url: str | None) -> str | None:
    if not url or not url.startswith(_PHOTO_URL_PREFIX):
        return None
    return quote(url, safe=_URL_SAFE)


def _data_uri(resource: Traversable, media_type: str) -> str:
    return f"data:{media_type};base64,{b64encode(resource.read_bytes()).decode('ascii')}"


def _stylesheet() -> Traversable:
    return files(_PACKAGE) / "templates" / _PAPER_CSS


def _embedded_font(fonts: Traversable, file: str) -> str:
    return _data_uri(fonts / file, "font/woff2")


def _font_faces(fonts: Traversable, url: Callable[[Traversable, str], str]) -> str:
    faces = json.loads((fonts / "fonts.json").read_text("utf-8"))
    return "".join(
        "@font-face{"
        f'font-family:"{face["family"]}";font-style:{face["style"]};font-weight:{face["weight"]};'
        # block: never print with a fallback font while the embedded one is decoded.
        "font-display:block;"
        f'src:url({url(fonts, face["file"])}) format("woff2");'
        f"unicode-range:{face['unicode_range']}"
        "}"
        for face in faces
    )
