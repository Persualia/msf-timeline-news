import asyncio

from msf_timeline_news.application.get_health import GetHealth
from msf_timeline_news.domain.health import ComponentHealth, HealthStatus
from tests.fakes import FIXED_NOW, FixedClock, StubHealthCheck


def test_reports_version_and_check_time() -> None:
    use_case = GetHealth(version="1.2.3", clock=FixedClock())

    report = asyncio.run(use_case.execute())

    assert report.version == "1.2.3"
    assert report.checked_at == FIXED_NOW
    assert report.status is HealthStatus.OK


def test_collects_the_status_of_every_check() -> None:
    use_case = GetHealth(
        version="1.2.3",
        clock=FixedClock(),
        checks=[StubHealthCheck("database"), StubHealthCheck("feed", HealthStatus.DOWN)],
    )

    report = asyncio.run(use_case.execute())

    assert report.components == (
        ComponentHealth("database", HealthStatus.OK),
        ComponentHealth("feed", HealthStatus.DOWN),
    )
    assert report.status is HealthStatus.DOWN
