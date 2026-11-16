from msf_timeline_news.domain.health import ComponentHealth, HealthReport, HealthStatus
from tests.fakes import FIXED_NOW


def _report(*components: ComponentHealth) -> HealthReport:
    return HealthReport.from_components(
        version="1.0.0", checked_at=FIXED_NOW, components=components
    )


def test_report_without_components_is_healthy() -> None:
    assert _report().status is HealthStatus.OK


def test_report_is_down_when_any_component_is_down() -> None:
    report = _report(
        ComponentHealth("database", HealthStatus.OK),
        ComponentHealth("feed", HealthStatus.DOWN),
    )

    assert report.status is HealthStatus.DOWN
    assert not report.is_healthy
