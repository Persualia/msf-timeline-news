import pytest

from msf_timeline_news.domain.news import Tag, news_slug, news_url
from msf_timeline_news.domain.search import normalize_for_search


@pytest.mark.parametrize(
    ("url", "slug"),
    [
        ("https://www.msf.es/tema/ebola", "ebola"),
        ("https://www.msf.es/tema/gambia-0", "gambia-0"),
        ("https://www.msf.es/taxonomy/term/45", "term-45"),
    ],
)
def test_tag_slug(url: str, slug: str) -> None:
    assert Tag(name="x", url=url).slug == slug


def test_news_slug_round_trips_with_its_url() -> None:
    url = "https://www.msf.es/noticia/toda-vida-humana-merece-ser-salvada"

    assert news_url(news_slug(url)) == url


@pytest.mark.parametrize(
    ("text", "normalized"),
    [
        ("Sudán  del Sur", "sudan del sur"),
        ("ÉBOLA en Guinea-Bissau", "ebola en guinea-bissau"),
        (f"Niños{chr(0xA0)}y niñas", "ninos y ninas"),
    ],
)
def test_normalize_for_search_ignores_case_accents_and_spacing(text: str, normalized: str) -> None:
    assert normalize_for_search(text) == normalized
