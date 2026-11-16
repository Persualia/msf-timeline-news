from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Self


class HealthStatus(StrEnum):
    OK = "ok"
    DOWN = "down"


@dataclass(frozen=True, slots=True)
class ComponentHealth:
    name: str
    status: HealthStatus


@dataclass(frozen=True, slots=True)
class HealthReport:
    status: HealthStatus
    version: str
    checked_at: datetime
    components: tuple[ComponentHealth, ...]

    @classmethod
    def from_components(
        cls,
        *,
        version: str,
        checked_at: datetime,
        components: tuple[ComponentHealth, ...],
    ) -> Self:
        """The service is only healthy when every dependency it relies on is healthy."""
        status = (
            HealthStatus.OK
            if all(c.status is HealthStatus.OK for c in components)
            else HealthStatus.DOWN
        )
        return cls(status=status, version=version, checked_at=checked_at, components=components)

    @property
    def is_healthy(self) -> bool:
        return self.status is HealthStatus.OK
