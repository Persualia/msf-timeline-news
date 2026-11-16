from alembic import command
from alembic.config import Config


def test_migrations_match_the_schema_definition(alembic_config: Config) -> None:
    # Fails when tables.py changes without a matching `make db-revision`.
    command.check(alembic_config)
