import asyncio
from collections.abc import Sequence

from msf_timeline_news.application.ports import Clock, HealthCheck
from msf_timeline_news.domain.health import ComponentHealth, HealthReport


class GetHealth:
    def __init__(self, *, version: str, clock: Clock, checks: Sequence[HealthCheck] = ()) -> None:
        self._version = version
        self._clock = clock
        self._checks = tuple(checks)

    async def execute(self) -> HealthReport:
        statuses = await asyncio.gather(*(check.check() for check in self._checks))
        components = tuple(
            ComponentHealth(name=check.name, status=status)
            for check, status in zip(self._checks, statuses, strict=True)
        )
        return HealthReport.from_components(
            version=self._version,
            checked_at=self._clock.now(),
            components=components,
        )
