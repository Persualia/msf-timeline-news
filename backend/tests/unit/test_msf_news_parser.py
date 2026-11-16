import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from msf_timeline_news.domain.news import (
    Author,
    NewsArticle,
    NewsParseError,
    RelatedNews,
    RelatedNewsSource,
    Tag,
)
from msf_timeline_news.infrastructure.msf_news_parser import ScraplingNewsPageParser

FIXTURES = Path(__file__).parent / "fixtures"
URL = "https://www.msf.es/noticia/cisjordania-hebron"
CET = timezone(timedelta(hours=1))
MSF = Author(name="MSF", url="https://www.msf.es/autor/msf")

# Pages under fixtures/msf/ are real downloads trimmed to what the parser reads: the <head> data
# sources (description, dataLayer, JSON-LD) and the <article>, without share/breadcrumb blocks.
MADAGASCAR = "la-crisis-climatica-azota-madagascar-una-combinacion-letal-malaria-y-desnutricion"
MANUAL_RELATED = "toda-vida-humana-merece-ser-salvada"
BLOG = "km-43-erna-rijnierse-sudan-del-sur"
LANDING = "emergencia-terremoto-venezuela"


def news_page(
    *,
    article: dict[str, Any] | None = None,
    tags: dict[str, str] | None = None,
    description: str | None = "Resumen de la noticia.",
    body: str = "",
) -> str:
    """Minimal page with the same embedded data sources as a real msf.es news page.

    ``body`` is the HTML inside ``article.node-detail``.
    """
    article = (
        {
            "@type": "NewsArticle",
            "headline": "Titular",
            "datePublished": "2016-03-01T10:00:00+0100",
            "image": {"@type": "ImageObject", "url": ["https://www.msf.es/img.jpg"]},
        }
        if article is None
        else article
    )
    tags = {"pais_puesto": "Sudán", "contexto": "Epidemia", "actividad_medica": "N/D"} | (
        tags or {}
    )
    meta = f'<meta name="description" content="{description}">' if description is not None else ""
    return (
        "<html><head>"
        f"<script>var dataLayer_tags = {json.dumps(tags)};</script>"
        f"{meta}"
        '<script type="application/ld+json">'
        f"{json.dumps({'@context': 'https://schema.org', '@graph': [article]})}"
        "</script></head><body><h1><span>Titular</span></h1>"
        f'<article class="node-detail news">{body}</article></body></html>'
    )


def components(*sections: str) -> str:
    return f'<div class="node-detail__components-content">{"".join(sections)}</div>'


def component(kind: str, inner: str) -> str:
    return f'<section class="paragraph paragraph--type--{kind}">{inner}</section>'


@pytest.fixture(scope="module")
def parser() -> ScraplingNewsPageParser:
    return ScraplingNewsPageParser()


def parse_fixture(parser: ScraplingNewsPageParser, slug: str) -> NewsArticle:
    html = (FIXTURES / "msf" / f"{slug}.html").read_text(encoding="utf-8")
    return parser.parse(url=f"https://www.msf.es/noticia/{slug}", html=html)


# --- Real pages --------------------------------------------------------------------------------


def test_page_without_article_markup_keeps_its_metadata(parser: ScraplingNewsPageParser) -> None:
    html = (FIXTURES / "msf_news_page.html").read_text(encoding="utf-8")

    article = parser.parse(url=URL, html=html)

    assert article == NewsArticle(
        url=URL,
        title=(
            "Cisjordania: las restricciones impuestas por Israel en Hebrón impiden "
            "el acceso a la atención médica"
        ),
        subtitle=None,
        published_at=datetime(2026, 11, 6, 17, 12, 59, tzinfo=CET),
        summary=(
            "Las restricciones impuestas por Israel en Hebrón dificultan el acceso "
            "a la atención médica & servicios esenciales."
        ),
        image_url=(
            "https://www.msf.es/sites/default/files/styles/wide_card_desktop/public/"
            "MSB254981.jpg?h=56d0ca2e&itok=Fv7bvCBG"
        ),
        authors=(),
        tags=(),
        countries=("Palestina", "Israel"),
        contexts=("Conflicto armado",),
        medical_activities=(),
        related_news=(),
    )


def test_modern_article_with_hero(parser: ScraplingNewsPageParser) -> None:
    article = parse_fixture(parser, MADAGASCAR)

    assert article.subtitle is not None
    assert article.subtitle.startswith("Soanary, madre de un niño de 4 años")
    assert article.summary is not None
    assert article.authors == (MSF,)
    assert article.tags == (
        Tag(name="Madagascar", url="https://www.msf.es/tema/madagascar"),
        Tag(name="Malaria (paludismo)", url="https://www.msf.es/tema/malaria-paludismo"),
        Tag(name="Desnutrición", url="https://www.msf.es/tema/desnutricion"),
        Tag(name="Crisis climática", url="https://www.msf.es/taxonomy/term/45"),
    )
    # The JSON-LD card image wins over the hero banner.
    assert article.image_url == (
        "https://www.msf.es/sites/default/files/styles/wide_card_desktop/public/"
        "MSB192482.jpg?h=82f92a78&itok=D1P84TNN"
    )
    assert not article.is_blog_post


def test_automatic_related_list_is_kept_with_its_source(parser: ScraplingNewsPageParser) -> None:
    article = parse_fixture(parser, MADAGASCAR)

    assert [r.source for r in article.related_news] == [RelatedNewsSource.AUTOMATIC] * 4
    assert article.related_news[0] == RelatedNews(
        url=(
            "https://www.msf.es/noticia/"
            "cop31-lideres-mundiales-deben-intensificar-urgentemente-accion-climatica-proteger-salud"
        ),
        source=RelatedNewsSource.AUTOMATIC,
    )


def test_manual_related_list_may_link_other_content_types(
    parser: ScraplingNewsPageParser,
) -> None:
    article = parse_fixture(parser, MANUAL_RELATED)

    assert article.related_news == tuple(
        RelatedNews(url=f"https://www.msf.es/{path}", source=RelatedNewsSource.MANUAL)
        for path in (
            "noticia/al-menos-100-desaparecidos-gravisimo-naufragio-las-costas-libia",
            "video/david-noguera-presidente-msf-volvemos-al-mediterraneo-no-tenemos-opcion",
            "noticia/nuevo-barco-reanudamos-nuestras-operaciones-busqueda-y-rescate-mediterraneo",
        )
    )


def test_hero_image_is_the_fallback_when_json_ld_has_no_image(
    parser: ScraplingNewsPageParser,
) -> None:
    html = news_page(
        article={
            "@type": "NewsArticle",
            "headline": "Titular",
            "datePublished": "2016-03-01T10:00:00+0100",
        },
        body='<section class="hero"><img src="/sites/default/files/hero.jpg" alt=""></section>',
    )

    assert parser.parse(url=URL, html=html).image_url == (
        "https://www.msf.es/sites/default/files/hero.jpg"
    )


def test_solidarity_blog_post_without_subtitle_or_summary(
    parser: ScraplingNewsPageParser,
) -> None:
    article = parse_fixture(parser, BLOG)

    assert article.is_blog_post
    assert article.title == "EL KM. 43 (por Erna Rijnierse, Sudán del Sur)"
    assert (article.subtitle, article.summary) == (None, None)
    assert article.authors == (MSF,)
    assert article.related_news == ()


def test_landing_page_without_news_article_is_rejected(parser: ScraplingNewsPageParser) -> None:
    # A hub page with no JSON-LD NewsArticle and no publication date anywhere on the page.
    with pytest.raises(NewsParseError, match="not a news article"):
        parse_fixture(parser, LANDING)


# --- Markup ------------------------------------------------------------------------------------


def test_related_lists_ignore_other_components(parser: ScraplingNewsPageParser) -> None:
    html = news_page(
        body=components(
            component("free-text", '<p><a href="/noticia/en-el-texto">enlace</a></p>'),
            component("manual-list", '<a href="/noticia/a">A</a><a href="/noticia/a">A</a>'),
            component("automatic-list", '<a href="/noticia/b">B</a><a href="?page=1">Más</a>'),
        )
    )

    assert parser.parse(url=URL, html=html).related_news == (
        RelatedNews(url="https://www.msf.es/noticia/a", source=RelatedNewsSource.MANUAL),
        RelatedNews(url="https://www.msf.es/noticia/b", source=RelatedNewsSource.AUTOMATIC),
    )


def test_repeated_keywords_are_deduplicated(parser: ScraplingNewsPageParser) -> None:
    keywords = '<a href="/tema/sudan">Sudán</a>' * 2 + '<a href="/tema/gambia-0">Gambia</a>'
    html = news_page(body=f'<div class="tags">{keywords}</div>')

    assert parser.parse(url=URL, html=html).tags == (
        Tag(name="Sudán", url="https://www.msf.es/tema/sudan"),
        Tag(name="Gambia", url="https://www.msf.es/tema/gambia-0"),
    )


def test_byline_without_link_keeps_the_name(parser: ScraplingNewsPageParser) -> None:
    html = news_page(body='<div class="node-detail__author"> Ana y Luis </div>')

    assert parser.parse(url=URL, html=html).authors == (Author(name="Ana y Luis", url=None),)


def test_empty_byline_yields_no_author(parser: ScraplingNewsPageParser) -> None:
    html = news_page(body='<div class="node-detail__author">  </div>')

    assert parser.parse(url=URL, html=html).authors == ()


def test_subtitle_inline_markup_does_not_add_spaces(parser: ScraplingNewsPageParser) -> None:
    html = news_page(body='<h2 class="node-detail__subtitle"> Más de <b>8.400</b>\n personas</h2>')

    assert parser.parse(url=URL, html=html).subtitle == "Más de 8.400 personas"


# --- Metadata ------------------------------------------------------------------------------


def test_not_available_tag_becomes_empty_tuple(parser: ScraplingNewsPageParser) -> None:
    article = parser.parse(url=URL, html=news_page(tags={"pais_puesto": "N/D"}))

    assert article.countries == ()


def test_comma_separated_tags_are_split_and_trimmed(parser: ScraplingNewsPageParser) -> None:
    html = news_page(tags={"actividad_medica": "Salud mental ,Nutrición,, Cirugía"})

    article = parser.parse(url=URL, html=html)

    assert article.medical_activities == ("Salud mental", "Nutrición", "Cirugía")


def test_missing_datalayer_yields_empty_tags(parser: ScraplingNewsPageParser) -> None:
    html = news_page().replace("var dataLayer_tags", "var otherTags")

    article = parser.parse(url=URL, html=html)

    assert (article.countries, article.contexts, article.medical_activities) == ((), (), ())


def test_article_without_image_has_no_image_url(parser: ScraplingNewsPageParser) -> None:
    html = news_page(
        article={
            "@type": "NewsArticle",
            "headline": "Titular",
            "datePublished": "2012-05-01T09:00:00+0200",
        }
    )

    assert parser.parse(url=URL, html=html).image_url is None


@pytest.mark.parametrize(
    ("image", "expected"),
    [
        ("https://www.msf.es/a.jpg", "https://www.msf.es/a.jpg"),
        ({"@type": "ImageObject", "url": "https://www.msf.es/a.jpg"}, "https://www.msf.es/a.jpg"),
        (
            [{"@type": "ImageObject", "url": []}, "https://www.msf.es/b.jpg"],
            "https://www.msf.es/b.jpg",
        ),
    ],
)
def test_accepts_every_schema_org_image_shape(
    parser: ScraplingNewsPageParser, image: Any, expected: str
) -> None:
    html = news_page(
        article={
            "@type": "NewsArticle",
            "headline": "Titular",
            "datePublished": "2016-03-01T10:00:00+0100",
            "image": image,
        }
    )

    assert parser.parse(url=URL, html=html).image_url == expected


def test_missing_description_yields_no_summary(parser: ScraplingNewsPageParser) -> None:
    assert parser.parse(url=URL, html=news_page(description=None)).summary is None


def test_missing_date_published_raises(parser: ScraplingNewsPageParser) -> None:
    html = news_page(article={"@type": "NewsArticle", "headline": "Titular"})

    with pytest.raises(NewsParseError, match="datePublished"):
        parser.parse(url=URL, html=html)


@pytest.mark.parametrize("value", ["ayer", "2016-03-01T10:00:00"])
def test_invalid_or_naive_date_published_raises(
    parser: ScraplingNewsPageParser, value: str
) -> None:
    html = news_page(
        article={"@type": "NewsArticle", "headline": "Titular", "datePublished": value}
    )

    with pytest.raises(NewsParseError, match="datePublished"):
        parser.parse(url=URL, html=html)


def test_missing_headline_raises(parser: ScraplingNewsPageParser) -> None:
    html = news_page(
        article={"@type": "NewsArticle", "headline": "  ", "datePublished": "2016-03-01T10:00:00Z"}
    )

    with pytest.raises(NewsParseError, match="headline"):
        parser.parse(url=URL, html=html)


def test_page_without_news_article_json_ld_raises(parser: ScraplingNewsPageParser) -> None:
    html = news_page(article={"@type": "WebPage", "name": "Portada"})

    with pytest.raises(NewsParseError, match="NewsArticle"):
        parser.parse(url=URL, html=html)
