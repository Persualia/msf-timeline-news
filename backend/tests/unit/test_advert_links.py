from urllib.parse import parse_qsl, urlsplit

import pytest

from msf_timeline_news.application.on_this_day import Medium
from msf_timeline_news.domain.advert import MEMBERSHIP_URL, Advert, AdvertFormat
from msf_timeline_news.infrastructure.paper.advert_links import AdvertTracking

FALDON_V2 = Advert(AdvertFormat.FALDON, 2)
TAGGED = AdvertTracking(source="msf-times", medium="web", campaign="socios-2026")


def query(url: str) -> list[tuple[str, str]]:
    return parse_qsl(urlsplit(url).query, keep_blank_values=True)


def test_without_tags_the_link_is_the_bare_membership_page() -> None:
    assert AdvertTracking().url_for(FALDON_V2) == MEMBERSHIP_URL
    assert AdvertTracking().url_for(FALDON_V2, Medium.PDF) == MEMBERSHIP_URL


def test_configured_tags_come_with_the_format_and_variant_as_content() -> None:
    url = TAGGED.url_for(FALDON_V2)

    assert url.startswith(f"{MEMBERSHIP_URL}?")
    assert query(url) == [
        ("utm_source", "msf-times"),
        ("utm_medium", "web"),
        ("utm_campaign", "socios-2026"),
        ("utm_content", "faldon-v2"),
    ]


def test_empty_tags_are_left_out() -> None:
    url = AdvertTracking(campaign="socios").url_for(Advert(AdvertFormat.ROBAPAGINAS, 6))

    assert query(url) == [("utm_campaign", "socios"), ("utm_content", "robapaginas-v6")]


@pytest.mark.parametrize(("pdf_medium", "expected"), [("pdf", "pdf"), ("", "web")])
def test_pdf_has_its_own_medium_when_configured(pdf_medium: str, expected: str) -> None:
    tracking = AdvertTracking(source="msf-times", medium="web", pdf_medium=pdf_medium)

    assert dict(query(tracking.url_for(FALDON_V2, Medium.PDF)))["utm_medium"] == expected
    assert dict(query(tracking.url_for(FALDON_V2, Medium.WEB)))["utm_medium"] == "web"


def test_parameters_of_the_base_url_are_kept_and_its_tags_replaced() -> None:
    tracking = AdvertTracking(
        url="https://www.msf.es/socio?ref=paper&utm_source=old&empty=#form",
        source="msf-times",
    )

    url = tracking.url_for(FALDON_V2)

    assert urlsplit(url).fragment == "form"
    assert query(url) == [
        ("ref", "paper"),
        ("empty", ""),
        ("utm_source", "msf-times"),
        ("utm_content", "faldon-v2"),
    ]


def test_tags_are_encoded() -> None:
    url = AdvertTracking(campaign="socios & más").url_for(FALDON_V2)

    assert "utm_campaign=socios+%26+m%C3%A1s" in url


def test_printed_address_has_no_scheme_nor_tags() -> None:
    assert TAGGED.display_url == "msf.es/que-puedo-hacer-yo/socio"
