import asyncio
from datetime import UTC, datetime

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from msf_timeline_news.infrastructure.persistence.engine import create_engine

URL = "https://www.msf.es/noticia/migrated"


def test_migrations_match_the_schema_definition(alembic_config: Config) -> None:
    # Fails when tables.py changes without a matching `make db-revision`.
    command.check(alembic_config)


def _execute(database_url: str, sql: str, **params: object) -> list[tuple[object, ...]]:
    """Runs one statement in its own engine and loop, as Alembic does with its migrations."""

    async def run() -> list[tuple[object, ...]]:
        engine = create_engine(database_url)
        try:
            async with engine.begin() as conn:
                result = await conn.execute(text(sql), params)
                return [tuple(row) for row in result] if result.returns_rows else []
        finally:
            await engine.dispose()

    return asyncio.run(run())


def test_published_day_is_backfilled_in_the_site_timezone(
    alembic_config: Config, database_url: str
) -> None:
    command.downgrade(alembic_config, "a9fc56965066")
    try:
        _execute(database_url, "DELETE FROM pages WHERE url = :url", url=URL)
        _execute(database_url, "INSERT INTO pages (url) VALUES (:url)", url=URL)
        _execute(
            database_url,
            "INSERT INTO news (url, title, published_at, published_year, published_month)"
            " VALUES (:url, 'Titular', :published_at, 2020, 2)",
            url=URL,
            # 23:30 UTC on 31 January is 1 February in Madrid.
            published_at=datetime(2020, 1, 31, 23, 30, tzinfo=UTC),
        )
    finally:
        command.upgrade(alembic_config, "head")

    days = _execute(database_url, "SELECT published_day FROM news WHERE url = :url", url=URL)
    _execute(database_url, "DELETE FROM pages WHERE url = :url", url=URL)
    assert days == [(1,)]
