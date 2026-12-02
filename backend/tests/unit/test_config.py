from typing import Literal

import pytest
from pydantic import ValidationError

from msf_timeline_news.config import Settings

REMOTE_URL = "postgresql+asyncpg://app:secret@db.example.com:5432/postgres?ssl=require"


@pytest.fixture(autouse=True)
def _no_database_url_in_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_DATABASE_URL", raising=False)


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_deployed_environments_require_an_explicit_database_url(
    environment: Literal["staging", "production"],
) -> None:
    with pytest.raises(ValidationError, match="APP_DATABASE_URL must be set"):
        Settings(environment=environment, _env_file=None)


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_deployed_environments_accept_a_database_url(
    environment: Literal["staging", "production"],
) -> None:
    settings = Settings(environment=environment, database_url=REMOTE_URL, _env_file=None)

    assert settings.database_url == REMOTE_URL


def test_local_environment_defaults_to_the_compose_database() -> None:
    settings = Settings(environment="local", _env_file=None)

    assert "127.0.0.1:5433" in settings.database_url
