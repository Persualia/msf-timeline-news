from fastapi import APIRouter, Response, status

from msf_timeline_news.entrypoints.api.dependencies import GetHealthDep
from msf_timeline_news.entrypoints.api.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": HealthResponse}},
)
async def get_health(get_health: GetHealthDep, response: Response) -> HealthResponse:
    report = await get_health.execute()
    if not report.is_healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse.from_domain(report)
