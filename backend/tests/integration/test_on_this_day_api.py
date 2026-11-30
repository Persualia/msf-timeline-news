"""HTTP layer of "on this day" over in-memory queries and the real HTML renderer."""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from msf_timeline_news.application.get_health import GetHealth
from msf_timeline_news.application.on_this_day import OnThisDay
from msf_timeline_news.application.timeline import Timeline
from msf_timeline_news.entrypoints.api.app import build_api
from msf_timeline_news.infrastructure.paper.renderer import JinjaFrontPageRenderer
from tests.fakes import (
    FixedClock,
    InMemoryNewsQueries,
    InMemoryNewsRepository,
    InMemoryOnThisDayQueries,
    make_story,
)

# 20 November 2026 in Madrid.
NOW = datetime(2026, 11, 19, 23, 30, tzinfo=UTC)


@pytest.fixture
def client() -> Iterator[TestClient]:
    clock = FixedClock(NOW)
    queries = InMemoryOnThisDayQueries(
        [
            make_story("gaza", 2012, title="Emergencia en Gaza", countries=("Palestina",)),
            make_story("ebola", 2014, title="Brote de ébola"),
            make_story("navidad", 2013, month=12, day=25),
        ]
    )
    app = build_api(
        title="test",
        version="1.0.0",
        get_health=GetHealth(version="1.0.0", clock=clock),
        timeline=Timeline.build(queries=InMemoryNewsQueries(), news=InMemoryNewsRepository()),
        on_this_day=OnThisDay.build(
            queries=queries, renderer=JinjaFrontPageRenderer(), clock=clock
        ),
    )
    with TestClient(app) as test_client:
        yield test_client


def test_edition_defaults_to_today_in_madrid(client: TestClient) -> None:
    response = client.get("/api/on-this-day")

    assert response.status_code == 200
    assert response.json() == {
        "date": "2026-11-20",
        "total": 2,
        "years": [{"year": 2012, "count": 1}, {"year": 2014, "count": 1}],
        "template": "duo",
        "pages": 1,
        "stories": [
            {
                "slug": "gaza",
                "url": "https://www.msf.es/noticia/gaza",
                "title": "Emergencia en Gaza",
                "year": 2012,
                "years_ago": 14,
                "place": "Palestina",
                "slot": "lead",
            },
            {
                "slug": "ebola",
                "url": "https://www.msf.es/noticia/ebola",
                "title": "Brote de ébola",
                "year": 2014,
                "years_ago": 12,
                "place": None,
                "slot": "secondary",
            },
        ],
    }


def test_edition_of_a_given_date(client: TestClient) -> None:
    body = client.get("/api/on-this-day", params={"date": "2013-11-20"}).json()

    assert body["date"] == "2013-11-20"
    assert [story["slug"] for story in body["stories"]] == ["gaza"]
    assert body["template"] == "poster"


def test_edition_without_news(client: TestClient) -> None:
    body = client.get("/api/on-this-day", params={"date": "2026-07-01"}).json()

    assert body == {
        "date": "2026-07-01",
        "total": 0,
        "years": [],
        "template": "empty",
        "pages": 1,
        "stories": [],
    }


def test_invalid_date_is_rejected(client: TestClient) -> None:
    assert client.get("/api/on-this-day", params={"date": "20-11"}).status_code == 422
    assert client.get("/api/on-this-day/paper", params={"date": "2026-02-30"}).status_code == 422


def test_paper_is_an_html_document(client: TestClient) -> None:
    response = client.get("/api/on-this-day/paper", params={"date": "2026-12-25"})

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert response.text.startswith("<!doctype html>")
    assert 'class="paper-sepia"' in response.text
    assert "Viernes, 25 de diciembre de 2026" in response.text
    assert "https://www.msf.es/noticia/navidad" in response.text


def test_paper_defaults_to_today_and_accepts_white_paper(client: TestClient) -> None:
    response = client.get("/api/on-this-day/paper", params={"paper": "white"})

    assert 'class="paper-white"' in response.text
    assert "Emergencia en Gaza" in response.text


def test_unknown_paper_is_rejected(client: TestClient) -> None:
    assert client.get("/api/on-this-day/paper", params={"paper": "pink"}).status_code == 422
