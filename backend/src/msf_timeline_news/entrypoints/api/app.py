from collections.abc import Callable
from contextlib import AbstractAsyncContextManager

from fastapi import FastAPI

from msf_timeline_news.application.get_health import GetHealth
from msf_timeline_news.application.on_this_day import OnThisDay
from msf_timeline_news.application.timeline import Timeline
from msf_timeline_news.entrypoints.api.routes import health, news
from msf_timeline_news.entrypoints.api.routes import on_this_day as on_this_day_routes

API_PREFIX = "/api"

Lifespan = Callable[[FastAPI], AbstractAsyncContextManager[None]]


def build_api(
    *,
    title: str,
    version: str,
    get_health: GetHealth,
    timeline: Timeline,
    on_this_day: OnThisDay,
    lifespan: Lifespan | None = None,
) -> FastAPI:
    # Docs live under /api so the frontend proxy exposes them too.
    app = FastAPI(
        title=title,
        version=version,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.get_health = get_health
    app.state.timeline = timeline
    app.state.on_this_day = on_this_day
    app.include_router(health.router, prefix=API_PREFIX)
    app.include_router(news.router, prefix=API_PREFIX)
    app.include_router(on_this_day_routes.router, prefix=API_PREFIX)
    return app
