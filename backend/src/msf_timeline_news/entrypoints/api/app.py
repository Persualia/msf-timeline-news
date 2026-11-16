from fastapi import FastAPI

from msf_timeline_news.application.get_health import GetHealth
from msf_timeline_news.entrypoints.api.routes import health

API_PREFIX = "/api"


def build_api(*, title: str, version: str, get_health: GetHealth) -> FastAPI:
    # Docs live under /api so the frontend proxy exposes them too.
    app = FastAPI(
        title=title,
        version=version,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
    )
    app.state.get_health = get_health
    app.include_router(health.router, prefix=API_PREFIX)
    return app
