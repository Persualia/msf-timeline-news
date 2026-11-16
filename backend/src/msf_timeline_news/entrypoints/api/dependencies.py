from typing import Annotated, cast

from fastapi import Depends, Request

from msf_timeline_news.application.get_health import GetHealth


def get_health_use_case(request: Request) -> GetHealth:
    return cast("GetHealth", request.app.state.get_health)


GetHealthDep = Annotated[GetHealth, Depends(get_health_use_case)]
