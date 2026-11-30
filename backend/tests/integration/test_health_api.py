from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from msf_timeline_news.application.get_health import GetHealth
from msf_timeline_news.application.timeline import Timeline
from msf_timeline_news.bootstrap import create_app
from msf_timeline_news.config import Settings
from msf_timeline_news.domain.health import HealthStatus
from msf_timeline_news.entrypoints.api.app import build_api
from tests.fakes import (
    FixedClock,
    InMemoryNewsQueries,
    InMemoryNewsRepository,
    StubHealthCheck,
    make_on_this_day,
)


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app(Settings(environment="test", version="9.9.9"))
    with TestClient(app) as test_client:
        yield test_client


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == "9.9.9"
    assert body["components"] == []


def test_health_returns_503_when_a_dependency_is_down() -> None:
    get_health = GetHealth(
        version="1.0.0",
        clock=FixedClock(),
        checks=[StubHealthCheck("database", HealthStatus.DOWN)],
    )
    timeline = Timeline.build(queries=InMemoryNewsQueries(), news=InMemoryNewsRepository())
    app = build_api(
        title="test",
        version="1.0.0",
        get_health=get_health,
        timeline=timeline,
        on_this_day=make_on_this_day(),
    )

    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "down",
        "version": "1.0.0",
        "checked_at": "2026-01-01T12:00:00Z",
        "components": [{"name": "database", "status": "down"}],
    }


def test_openapi_schema_is_served_under_api_prefix(client: TestClient) -> None:
    assert client.get("/api/openapi.json").status_code == 200
