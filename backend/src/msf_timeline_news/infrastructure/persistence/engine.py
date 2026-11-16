from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


def create_engine(database_url: str) -> AsyncEngine:
    # pre_ping: the CLI may sit idle for minutes between requests while it throttles fetches.
    return create_async_engine(database_url, pool_pre_ping=True)
