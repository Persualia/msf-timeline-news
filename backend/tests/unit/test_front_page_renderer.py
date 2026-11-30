import re
from dataclasses import replace
from datetime import date

import pytest

from msf_timeline_news.application.on_this_day import DayCount, Edition, Medium, Paper, YearCount
from msf_timeline_news.domain.advert import ADVERT_COPIES, Advert, AdvertFormat
from msf_timeline_news.domain.front_page import Story, plan_front_page
from msf_timeline_news.infrastructure.paper.advert_links import AdvertTracking
from msf_timeline_news.infrastructure.paper.renderer import JinjaFrontPageRenderer
from tests.fakes import make_story
from tests.sample_paper import sample_stories

EDITION_DATE = date(2026, 11, 20)
PHOTO = "https://www.msf.es/sites/default/files/styles/wide_card_desktop/public/gaza.jpg?h=1&itok=a"


@pytest.fixture(scope="module")
def renderer() -> JinjaFrontPageRenderer:
    return JinjaFrontPageRenderer()


def edition(stories: list[Story], **overrides: object) -> Edition:
    years = sorted({s.year for s in stories})
    values: dict[str, object] = {
        "date": EDITION_DATE,
        "front_page": plan_front_page(stories, EDITION_DATE),
        "year_counts": tuple(YearCount(y, sum(s.year == y for s in stories)) for y in years),
        "archive_first_year": 2004,
    }
    return Edition(**(values | overrides))  # type: ignore[arg-type]


LEAD = make_story(
    "gaza",
    2016,
    title="Respuesta de emergencia en Gaza",
    subtitle="Un equipo médico pudo acceder a la Franja.",
    summary="Texto del resumen, distinto de la entradilla.",
    image_url=PHOTO,
    countries=("Palestina",),
    contexts=("Conflicto armado", "Cirugía", "Salud mental"),
)


def test_masthead_carries_the_edition_data(renderer: JinjaFrontPageRenderer) -> None:
    html = renderer.render(edition([LEAD, make_story("b", 2019)]), paper=Paper.SEPIA)

    assert html.startswith("<!doctype html>")
    assert '<html lang="es" class="paper-sepia">' in html
    assert "MSF Times" in html
    assert "Viernes, 20 de noviembre de 2026" in html
    assert "Núm. 324" in html
    assert "Hemeroteca 2004\N{EN DASH}2026" in html
    assert "2 noticias" in html
    assert "entre 2016 y 2019" in html


def test_story_prints_kicker_headline_link_dateline_and_texts(
    renderer: JinjaFrontPageRenderer,
) -> None:
    html = renderer.render(edition([LEAD]), paper=Paper.SEPIA)

    assert "Conflicto armado · Cirugía</p>" in html
    assert '<a href="https://www.msf.es/noticia/gaza">Respuesta de emergencia en Gaza</a>' in html
    assert '<span class="place">Palestina</span>' in html
    assert '<span class="age">Hace 10 años</span>' in html
    assert '<span class="year">2016</span>' in html
    assert "Un equipo médico pudo acceder a la Franja." in html
    assert "Texto del resumen, distinto de la entradilla." in html
    assert "Sigue en msf.es" in html
    assert "Foto: msf.es" in html
    assert f"background-image:url('{PHOTO.replace('&', '&amp;')}')" in html
    assert 'aria-label="Mapa de situación: Palestina"' in html


def test_photo_frame_has_the_proportion_of_the_photo_and_links_to_the_news(
    renderer: JinjaFrontPageRenderer,
) -> None:
    html = renderer.render(edition([LEAD]), paper=Paper.SEPIA)

    assert (
        '<a class="photo__frame" href="https://www.msf.es/noticia/gaza" '
        'aria-label="Fotografía: Respuesta de emergencia en Gaza" style="aspect-ratio:756/472">'
    ) in html
    assert 'style="--photo-ratio:1.6017"' in html
    assert "background-size: contain" in html
    assert "background-size: cover" not in html


def test_map_links_to_the_news(renderer: JinjaFrontPageRenderer) -> None:
    html = renderer.render(edition([LEAD]), paper=Paper.SEPIA)

    assert (
        '<a class="map-link" href="https://www.msf.es/noticia/gaza" '
        'aria-label="Mapa de situación: Palestina">'
    ) in html


# One story (poster), few (duo), a compact page, a full page with strip and briefs, a dense
# page with two blocks of briefs, and inside pages.
@pytest.mark.parametrize(
    ("count", "template"),
    [(1, "poster"), (3, "duo"), (5, "compact"), (15, "full"), (20, "dense"), (28, "full")],
)
def test_every_story_ends_in_a_jump_to_its_news_and_every_brief_in_an_arrow(
    renderer: JinjaFrontPageRenderer, count: int, template: str
) -> None:
    html = renderer.render(edition(sample_stories(count)), paper=Paper.SEPIA)
    body = html.split("</style>")[-1]

    assert f'class="front front--{template} ' in body
    items = re.findall(
        r'<(?:article|li) class="(story [^"]*|archive__item|brief)">(.*?)</(?:article|li)>',
        body,
        re.S,
    )
    slots = {slot.split()[-1] for slot, _ in items}
    if template == "full":
        assert {"story--strip", "brief"} <= slots
    if template == "dense":
        assert "brief" in slots
    for slot, item in items:
        url = re.search(r'<a (?:class="brief__title" )?href="([^"]+)">([^<]*)</a>', item)
        assert url, slot
        if slot == "brief":
            # Only the arrow: the words would not fit the line of the place.
            assert "Sigue en msf.es" not in item.replace('aria-label="Sigue en msf.es', "")
            assert (
                f'<a class="brief__jump" href="{url[1]}" '
                f'aria-label="Sigue en msf.es: {url[2]}"><svg class="arrow"'
            ) in item
        else:
            assert f'<p class="jump"><a href="{url[1]}">Sigue en msf.es' in item, slot


def test_document_is_self_contained(renderer: JinjaFrontPageRenderer) -> None:
    html = renderer.render(edition([LEAD, make_story("b", 2019)]), paper=Paper.SEPIA)

    remote = set(re.findall(r"""(?:src|url)\s*[=(]\s*["']?(https?://[^"')&\s]+)""", html))
    assert remote == {PHOTO.split("&")[0]}
    assert "<script" not in html
    assert "<link" not in html
    assert "<img" not in html
    assert html.count("@font-face") == 22
    assert "feTurbulence" not in html
    assert "@page" in html


def test_white_paper_drops_the_texture(renderer: JinjaFrontPageRenderer) -> None:
    sepia = renderer.render(edition([LEAD]), paper=Paper.SEPIA)
    white = renderer.render(edition([LEAD]), paper=Paper.WHITE)

    assert "--grain:url(" in sepia
    assert "--grain:url(" not in white
    assert 'class="paper-white"' in white


def test_text_from_the_source_is_escaped(renderer: JinjaFrontPageRenderer) -> None:
    story = make_story("x", 2016, title='<script>alert("x")</script>', subtitle="a < b & c")

    html = renderer.render(edition([story]), paper=Paper.SEPIA)

    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "a &lt; b &amp; c" in html


@pytest.mark.parametrize(
    "image_url",
    [
        "https://evil.example/sites/default/files/styles/wide_card_desktop/public/x.jpg",
        "javascript:alert(1)//styles/wide_card_desktop/",
        "http://www.msf.es/sites/default/files/styles/wide_card_desktop/public/x.jpg",
    ],
)
def test_photos_from_other_origins_are_not_printed(
    renderer: JinjaFrontPageRenderer, image_url: str
) -> None:
    html = renderer.render(edition([make_story("x", 2016, image_url=image_url)]), paper=Paper.SEPIA)

    assert "photo__img" not in html.split("</style>")[-1]


def test_photo_url_cannot_break_out_of_the_css_url(renderer: JinjaFrontPageRenderer) -> None:
    image_url = "https://www.msf.es/styles/wide_card_desktop/a'b) c(d\\e.jpg"

    html = renderer.render(edition([make_story("x", 2016, image_url=image_url)]), paper=Paper.SEPIA)

    assert "url('https://www.msf.es/styles/wide_card_desktop/a%27b%29%20c%28d%5Ce.jpg')" in html


def test_story_without_known_place_gets_an_ornament_instead_of_a_map(
    renderer: JinjaFrontPageRenderer,
) -> None:
    html = renderer.render(
        edition([make_story("x", 2016, countries=("Atlántida",))]), paper=Paper.SEPIA
    )

    body = html.split("</style>")[-1]
    assert 'class="map"' not in body
    assert 'class="fleuron"' in body


def test_small_overflow_is_absorbed_by_the_front_page(renderer: JinjaFrontPageRenderer) -> None:
    stories = [make_story(f"s{i:02d}", 2005 + i // 2) for i in range(20)]

    html = renderer.render(edition(stories), paper=Paper.SEPIA)

    assert html.count('class="sheet ') == 1
    assert "Más breves</h3>" in html
    assert "Página 1 de 1" in html
    assert all(f"/noticia/s{i:02d}" in html for i in range(20))


def test_large_overflow_goes_to_inside_pages(renderer: JinjaFrontPageRenderer) -> None:
    stories = [make_story(f"s{i:02d}", 2000 + i // 2, image_url=PHOTO) for i in range(25)]

    html = renderer.render(edition(stories), paper=Paper.SEPIA)

    assert html.count('class="sheet ') == 2
    assert "Hemeroteca</h2>" in html
    assert "Página 2 de 2" in html
    assert all(f"/noticia/s{i:02d}" in html for i in range(25))
    inside = html.split('class="sheet sheet--archive"')[1]
    assert inside.count('class="photo__frame"') == 3


def test_edition_without_news_prints_a_notice_and_the_nearby_days(
    renderer: JinjaFrontPageRenderer,
) -> None:
    empty = edition(
        [],
        nearby_days=(DayCount(date(2026, 11, 19), 14), DayCount(date(2026, 11, 21), 0)),
    )

    html = renderer.render(empty, paper=Paper.SEPIA)

    assert "Hoy no hay noticias" in html
    assert "Ninguna noticia" in html
    assert "<span>19 de noviembre</span><strong>14 noticias</strong>" in html
    assert "<span>21 de noviembre</span><strong>ninguna</strong>" in html
    assert "Página 1 de 1" in html


# --- Advert ------------------------------------------------------------------------------------

TRACKING = AdvertTracking(source="msf-times", medium="web", campaign="socios", pdf_medium="pdf")


def adverts(html: str) -> list[str]:
    return re.findall(r'<aside class="advert [^"]*" aria-label="Anuncio">.*?</aside>', html, re.S)


def with_advert(page: Edition, advert: Advert) -> Edition:
    """The edition with another advert of a format its plan has room for."""
    front = page.front_page
    if advert.format is AdvertFormat.MEDIA_PAGINA:
        return replace(page, front_page=replace(front, inside_advert=advert))
    return replace(page, front_page=replace(front, advert=advert))


@pytest.mark.parametrize(
    ("count", "advert_format"),
    [
        (0, "faldon"),
        (1, "faldon"),
        (3, "faldon"),
        (5, "faldon"),
        (9, "robapaginas"),
        (15, "robapaginas"),
        (20, "robapaginas"),
    ],
)
def test_every_edition_prints_its_advert_linked_to_the_membership_page(
    count: int, advert_format: str
) -> None:
    page = edition(sample_stories(count))
    advert = page.front_page.advert

    html = JinjaFrontPageRenderer(tracking=TRACKING).render(page, paper=Paper.SEPIA)

    (printed,) = adverts(html)
    assert f"advert--{advert_format}" in printed
    assert advert.copy.headline in printed
    href = (
        "https://www.msf.es/que-puedo-hacer-yo/socio?utm_source=msf-times&amp;utm_medium=web"
        f"&amp;utm_campaign=socios&amp;utm_content={advert_format}-v{advert.variant}"
    )
    assert printed.count(f'href="{href}"') == 2
    assert ">Hazte socio/a<svg" in printed
    assert "msf.es/que-puedo-hacer-yo/socio</p>" in printed
    # Named for screen readers only: the page shows no "Anuncio" header.
    assert ">Anuncio<" not in printed


def test_robapaginas_takes_a_column_of_the_middle_row_and_the_figures_go_down(
    renderer: JinjaFrontPageRenderer,
) -> None:
    html = renderer.render(edition(sample_stories(9)), paper=Paper.SEPIA)

    thirds = html.split('<div class="band band--thirds">')[1].split('<div class="band ')[0]
    strip = html.split('<div class="band band--strip">')[1]
    assert "advert--robapaginas" in thirds
    assert "La hemeroteca en cifras" not in thirds
    assert "La hemeroteca en cifras" in strip.split("</main>")[0]


def test_faldon_goes_at_the_foot_of_the_page_under_the_double_rule(
    renderer: JinjaFrontPageRenderer,
) -> None:
    html = renderer.render(edition([LEAD]), paper=Paper.SEPIA)

    foot = html.split('<div class="foot">')[1]
    assert foot.lstrip().startswith('<aside class="advert advert--faldon')
    assert '<footer class="colophon">' in foot.split("</aside>")[1]


@pytest.mark.parametrize(
    ("advert_format", "count"),
    [(AdvertFormat.FALDON, 1), (AdvertFormat.ROBAPAGINAS, 9), (AdvertFormat.MEDIA_PAGINA, 28)],
)
@pytest.mark.parametrize("variant", range(1, len(ADVERT_COPIES) + 1))
def test_every_format_prints_the_whole_text_of_every_variant(
    renderer: JinjaFrontPageRenderer, advert_format: AdvertFormat, count: int, variant: int
) -> None:
    page = with_advert(edition(sample_stories(count)), Advert(advert_format, variant))
    copy = ADVERT_COPIES[variant - 1]

    (printed,) = [
        ad
        for ad in adverts(renderer.render(page, paper=Paper.SEPIA))
        if f"advert--{advert_format}" in ad
    ]

    assert copy.headline in printed
    assert copy.text is None or copy.text in printed


def test_advert_links_are_bare_without_tags(renderer: JinjaFrontPageRenderer) -> None:
    (printed,) = adverts(renderer.render(edition([LEAD]), paper=Paper.SEPIA))

    assert printed.count('href="https://www.msf.es/que-puedo-hacer-yo/socio"') == 2


def test_pdf_edition_tags_its_advert_with_the_pdf_medium() -> None:
    html = JinjaFrontPageRenderer(tracking=TRACKING).render(
        edition([LEAD]), paper=Paper.SEPIA, medium=Medium.PDF
    )

    assert "utm_medium=pdf&amp;" in adverts(html)[0]


@pytest.mark.parametrize(
    ("variant", "euros", "pictogram"), [(5, 12, "serum"), (6, 16, "muac"), (7, 21, "pills")]
)
@pytest.mark.parametrize(
    ("advert_format", "count"),
    [(AdvertFormat.FALDON, 1), (AdvertFormat.ROBAPAGINAS, 20), (AdvertFormat.MEDIA_PAGINA, 28)],
)
def test_fee_variant_prints_its_pictogram_and_monthly_amount(
    renderer: JinjaFrontPageRenderer,
    variant: int,
    euros: int,
    pictogram: str,
    advert_format: AdvertFormat,
    count: int,
) -> None:
    page = with_advert(edition(sample_stories(count)), Advert(advert_format, variant))

    (printed,) = [
        ad
        for ad in adverts(renderer.render(page, paper=Paper.SEPIA))
        if f"advert--{advert_format}" in ad
    ]

    assert "advert--fee" in printed
    assert f"<strong>{euros}&nbsp;€</strong><small>al mes</small>" in printed
    assert re.findall(r'<svg class="pictogram ([^"]+)"', printed) == [f"pictogram--{pictogram}"]


def test_last_inside_page_prints_the_half_page_advert(renderer: JinjaFrontPageRenderer) -> None:
    page = edition(sample_stories(28))
    assert page.front_page.inside_advert is not None

    html = renderer.render(page, paper=Paper.SEPIA)

    inside = html.split('class="sheet sheet--archive"')[-1]
    (printed,) = adverts(inside)
    assert "advert--media_pagina" in printed
    assert len(adverts(html)) == 2


# --- Shared assets -----------------------------------------------------------------------------


def test_with_an_assets_url_the_heavy_files_are_linked_not_embedded() -> None:
    renderer = JinjaFrontPageRenderer(assets_url="assets/")

    sepia = renderer.render(edition([LEAD]), paper=Paper.SEPIA)
    white = renderer.render(edition([LEAD]), paper=Paper.WHITE)

    assert "data:" not in sepia
    assert "@font-face" not in sepia
    assert '<link rel="stylesheet" href="assets/fonts.css">' in sepia
    assert '<link rel="stylesheet" href="assets/paper.css">' in sepia
    assert "--grain" not in sepia
    assert 'class="paper-sepia"' in sepia
    # The two papers differ in nothing but the class of the document.
    assert white == sepia.replace('class="paper-sepia"', 'class="paper-white"')
    # Only the stylesheet moves out: the page itself is the same.
    assert (
        sepia.split("</head>")[1]
        == JinjaFrontPageRenderer().render(edition([LEAD]), paper=Paper.SEPIA).split("</head>")[1]
    )


def test_asset_files_hold_everything_a_linked_document_needs() -> None:
    renderer = JinjaFrontPageRenderer(assets_url="assets/")
    files = renderer.asset_files()

    fonts_css = files["fonts.css"].decode()
    font_urls = re.findall(r"url\(([^)]+)\)", fonts_css)
    assert len(font_urls) == 22
    assert all(url in files and files[url][:4] == b"wOF2" for url in font_urls)
    assert "fonts/LICENSES.txt" in files
    assert files["paper.css"].startswith(b"/* MSF Times front page.")
    assert b'.paper-sepia {\n  --grain: url("paper-grain.png");\n}' in files["paper.css"]
    assert files["paper-grain.png"].startswith(b"\x89PNG")
