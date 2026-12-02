"""Composition root: the only place where ports are wired to concrete adapters."""

import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine

from msf_timeline_news.application.get_health import GetHealth
from msf_timeline_news.application.ingestion import (
    DiscoverNewsPages,
    FetchPages,
    GetIngestionStats,
    ImportPages,
    ParsePages,
)
from msf_timeline_news.application.on_this_day import OnThisDay
from msf_timeline_news.application.timeline import Timeline
from msf_timeline_news.config import Settings, get_settings
from msf_timeline_news.entrypoints import cli
from msf_timeline_news.entrypoints.api.app import build_api
from msf_timeline_news.infrastructure.browser_run import BrowserRunPageFetcher, Throttle
from msf_timeline_news.infrastructure.clock import SystemClock
from msf_timeline_news.infrastructure.logging import configure_logging
from msf_timeline_news.infrastructure.msf_news_parser import ScraplingNewsPageParser
from msf_timeline_news.infrastructure.msf_sitemap import MsfSitemapNewsUrlSource
from msf_timeline_news.infrastructure.page_archive import DirectoryPageArchive
from msf_timeline_news.infrastructure.paper.advert_links import AdvertTracking
from msf_timeline_news.infrastructure.paper.renderer import JinjaFrontPageRenderer
from msf_timeline_news.infrastructure.persistence.engine import create_engine
from msf_timeline_news.infrastructure.persistence.news_queries import (
    SqlAlchemyNewsQueries,
    SqlAlchemyOnThisDayQueries,
)
from msf_timeline_news.infrastructure.persistence.news_repository import PostgresNewsRepository
from msf_timeline_news.infrastructure.persistence.page_store import PostgresPageStore

# Rendering a page remotely can take a while; this bounds a single attempt.
_BROWSER_RUN_TIMEOUT_SECONDS = 120


def _create_engine(settings: Settings) -> AsyncEngine:
    return create_engine(
        settings.database_url,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(level=settings.log_level, json=settings.log_json)
    # Connections are opened lazily, on the first query.
    engine = _create_engine(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await engine.dispose()

    # Register infrastructure health checks (database, external feeds...) here as they appear.
    clock = SystemClock()
    get_health = GetHealth(version=settings.version, clock=clock, checks=())
    timeline = Timeline.build(
        queries=SqlAlchemyNewsQueries(engine), news=PostgresNewsRepository(engine)
    )
    return build_api(
        title=settings.name,
        version=settings.version,
        get_health=get_health,
        timeline=timeline,
        # A future PdfRenderer adapter (Gotenberg) is wired here, next to the HTML renderer.
        on_this_day=OnThisDay.build(
            queries=SqlAlchemyOnThisDayQueries(engine),
            renderer=JinjaFrontPageRenderer(
                tracking=AdvertTracking(
                    url=settings.advert_url,
                    source=settings.advert_utm_source,
                    medium=settings.advert_utm_medium,
                    campaign=settings.advert_utm_campaign,
                    pdf_medium=settings.advert_utm_medium_pdf,
                )
            ),
            clock=clock,
        ),
        lifespan=lifespan,
    )


@asynccontextmanager
async def ingestion_commands(settings: Settings) -> AsyncIterator[cli.IngestionCommands]:
    engine = _create_engine(settings)
    clock = SystemClock()
    store = PostgresPageStore(engine)
    parse = ParsePages(
        parser=ScraplingNewsPageParser(),
        store=store,
        news=PostgresNewsRepository(engine),
        clock=clock,
    )
    try:
        async with httpx2.AsyncClient(timeout=_BROWSER_RUN_TIMEOUT_SECONDS) as client:
            discover: DiscoverNewsPages | None = None
            fetch: FetchPages | None = None
            if settings.cf_account_id and settings.cf_api_token:
                fetcher = BrowserRunPageFetcher(
                    client=client,
                    account_id=settings.cf_account_id,
                    api_token=settings.cf_api_token.get_secret_value(),
                    throttle=Throttle(settings.fetch_min_interval_seconds),
                )
                discover = DiscoverNewsPages(
                    source=MsfSitemapNewsUrlSource(fetcher=fetcher), store=store
                )
                fetch = FetchPages(
                    fetcher=fetcher,
                    store=store,
                    clock=clock,
                    max_attempts=settings.fetch_max_attempts,
                )
            yield cli.IngestionCommands(
                stats=GetIngestionStats(store=store),
                parse=parse,
                import_pages=lambda directory: ImportPages(
                    archive=DirectoryPageArchive(directory), store=store, clock=clock
                ),
                discover=discover,
                fetch=fetch,
            )
    finally:
        await engine.dispose()


def run_cli() -> None:
    settings = get_settings()
    configure_logging(level=settings.log_level, json=settings.log_json)
    sys.exit(cli.main(sys.argv[1:], lambda: ingestion_commands(settings)))
