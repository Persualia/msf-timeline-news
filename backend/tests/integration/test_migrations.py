import asyncio
from datetime import UTC, datetime

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from msf_timeline_news.infrastructure.persistence.engine import create_engine
from msf_timeline_news.infrastructure.persistence.tables import metadata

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


async def test_row_level_security_is_enabled_on_every_table(db: AsyncEngine) -> None:
    async with db.connect() as conn:
        result = await conn.execute(
            text(
                "SELECT relname FROM pg_class"
                " WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'"
                " AND relrowsecurity"
            )
        )
        protected = set(result.scalars())

    assert protected == {*metadata.tables, "alembic_version"}


async def test_row_level_security_without_policies_hides_rows_from_other_roles(
    db: AsyncEngine,
) -> None:
    # Stands in for Supabase's REST API roles; everything is rolled back, the role included.
    async with db.connect() as conn, conn.begin() as transaction:
        await conn.execute(text("INSERT INTO pages (url) VALUES (:url)"), {"url": URL})
        await conn.execute(text("CREATE ROLE rest_api_reader NOLOGIN"))
        await conn.execute(text("GRANT SELECT ON pages TO rest_api_reader"))
        owner_count = (await conn.execute(text("SELECT count(*) FROM pages"))).scalar_one()
        await conn.execute(text("SET LOCAL ROLE rest_api_reader"))
        reader_count = (await conn.execute(text("SELECT count(*) FROM pages"))).scalar_one()
        await transaction.rollback()

    assert (owner_count, reader_count) == (1, 0)
