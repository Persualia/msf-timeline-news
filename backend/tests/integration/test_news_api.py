"""HTTP layer of the timeline over in-memory adapters (the SQL adapter has its own tests)."""

from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from msf_timeline_news.application.get_health import GetHealth
from msf_timeline_news.application.timeline import TagRef, Timeline
from msf_timeline_news.domain.news import RelatedNews, RelatedNewsSource, TagKind
from msf_timeline_news.entrypoints.api.app import build_api
from tests.fakes import (
    FixedClock,
    InMemoryNewsQueries,
    InMemoryNewsRepository,
    make_article,
    make_card,
    make_on_this_day,
)

EBOLA = TagRef(slug="ebola", name="Ébola", kind=TagKind.CONTEXT)


@pytest.fixture
def client() -> Iterator[TestClient]:
    queries = InMemoryNewsQueries(
        cards_=[
            make_card(
                "a",
                datetime(2014, 8, 1, 10, tzinfo=UTC),
                countries=("Sudán",),
                tags=(EBOLA,),
                summary="Brote en Sudán",
            ),
            make_card("b", datetime(2014, 10, 1, 10, tzinfo=UTC), countries=("Guinea",)),
            make_card("c", datetime(2015, 1, 1, 10, tzinfo=UTC), countries=("Chad",)),
        ],
        links={"https://www.msf.es/noticia/c": ["https://www.msf.es/noticia/a"]},
    )
    news = InMemoryNewsRepository()
    news.articles["https://www.msf.es/noticia/a"] = make_article(
        "https://www.msf.es/noticia/a",
        related_news=(
            RelatedNews(url="https://www.msf.es/noticia/b", source=RelatedNewsSource.MANUAL),
        ),
    )
    app = build_api(
        title="test",
        version="1.0.0",
        get_health=GetHealth(version="1.0.0", clock=FixedClock()),
        timeline=Timeline.build(queries=queries, news=news),
        on_this_day=make_on_this_day(),
    )
    with TestClient(app) as test_client:
        yield test_client


def slugs(body: dict[str, object]) -> list[str]:
    items = body["items"]
    assert isinstance(items, list)
    return [item["slug"] for item in items]


def test_list_returns_cards_and_follows_the_cursor(client: TestClient) -> None:
    first = client.get("/api/news", params={"limit": 2}).json()
    second = client.get("/api/news", params={"limit": 2, "cursor": first["next_cursor"]}).json()

    assert slugs(first) == ["c", "b"]
    assert slugs(second) == ["a"]
    assert second["next_cursor"] is None
    assert second["items"][0] == {
        "slug": "a",
        "url": "https://www.msf.es/noticia/a",
        "title": "Titular a",
        "published_at": "2014-08-01T10:00:00Z",
        "summary": "Brote en Sudán",
        "image_url": None,
        "is_blog_post": False,
        "countries": ["Sudán"],
        "contexts": [],
        "tags": [{"slug": "ebola", "name": "Ébola", "kind": "context"}],
    }


def test_repeated_parameters_are_alternatives(client: TestClient) -> None:
    response = client.get("/api/news", params={"country": ["Sudán", "Chad"]})

    assert slugs(response.json()) == ["c", "a"]


def test_text_and_dates_filter_the_list(client: TestClient) -> None:
    by_text = client.get("/api/news", params={"q": "SUDAN"})
    by_dates = client.get("/api/news", params={"from": "2014-09-01", "to": "2014-12-31"})

    assert slugs(by_text.json()) == ["a"]
    assert slugs(by_dates.json()) == ["b"]


@pytest.mark.parametrize("cursor", ["not-base64!", "eyJwIjogMX0"])
def test_invalid_cursor_is_a_bad_request(client: TestClient, cursor: str) -> None:
    assert client.get("/api/news", params={"cursor": cursor}).status_code == 400


def test_histogram_buckets_every_month(client: TestClient) -> None:
    body = client.get("/api/news/histogram", params={"country": "Guinea"}).json()

    assert (body["first"], body["last"], body["total"]) == ("2014-08", "2015-01", 1)
    assert [b["count"] for b in body["buckets"]] == [0, 0, 1, 0, 0, 0]


def test_facets_include_the_tag_kind(client: TestClient) -> None:
    body = client.get("/api/news/facets", params={"country": "Sudán"}).json()

    assert body["tags"] == [{"value": "ebola", "label": "Ébola", "count": 1, "kind": "context"}]
    assert {v["value"] for v in body["countries"]} == {"Sudán", "Guinea", "Chad"}


def test_country_year_has_no_country_filter(client: TestClient) -> None:
    body = client.get("/api/news/country-year", params={"country": "Chad"}).json()

    assert body["cells"] == [
        {"country": "Chad", "year": 2015, "count": 1},
        {"country": "Guinea", "year": 2014, "count": 1},
        {"country": "Sudán", "year": 2014, "count": 1},
    ]


def test_detail_includes_the_thread(client: TestClient) -> None:
    body = client.get("/api/news/a").json()

    assert body["slug"] == "a"
    assert body["authors"] == [{"name": "MSF", "url": "https://www.msf.es/autor/msf"}]
    assert [(i["relation"], i["news"]["slug"]) for i in body["thread"]] == [
        ("links_to", "b"),
        ("linked_from", "c"),
    ]
    assert body["external_links"] == []


def test_unknown_news_is_not_found(client: TestClient) -> None:
    assert client.get("/api/news/nope").status_code == 404
