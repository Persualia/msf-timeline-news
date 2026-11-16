from datetime import datetime
from typing import Self

from pydantic import BaseModel

from msf_timeline_news.domain.health import HealthReport, HealthStatus


class ComponentHealthResponse(BaseModel):
    name: str
    status: HealthStatus


class HealthResponse(BaseModel):
    status: HealthStatus
    version: str
    checked_at: datetime
    components: list[ComponentHealthResponse]

    @classmethod
    def from_domain(cls, report: HealthReport) -> Self:
        return cls(
            status=report.status,
            version=report.version,
            checked_at=report.checked_at,
            components=[
                ComponentHealthResponse(name=c.name, status=c.status) for c in report.components
            ],
        )
