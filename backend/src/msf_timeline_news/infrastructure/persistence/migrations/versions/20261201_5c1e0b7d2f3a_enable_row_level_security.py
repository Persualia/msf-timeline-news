"""enable row level security

Hosted PostgreSQL such as Supabase exposes the ``public`` schema through a REST API keyed by a
public token. With RLS enabled and no policies, that API sees no rows, while the backend, which
connects as the owner of the tables, is unaffected (owners bypass RLS unless it is FORCEd).

Revision ID: 5c1e0b7d2f3a
Revises: e407c302111c
Create Date: 2026-12-01 09:00:00.000000+00:00

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5c1e0b7d2f3a"
down_revision: str | Sequence[str] | None = "e407c302111c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Frozen list: a migration must not change with the application code.
_TABLES = (
    "alembic_version",
    "pages",
    "news",
    "news_related",
    "countries",
    "contexts",
    "news_countries",
    "news_contexts",
    "authors",
    "news_authors",
    "tags",
    "news_tags",
)


def _set_row_level_security(action: str) -> None:
    # Row level security is PostgreSQL-specific; other backends have no such API to protect.
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} {action} ROW LEVEL SECURITY")


def upgrade() -> None:
    """Upgrade schema."""
    _set_row_level_security("ENABLE")


def downgrade() -> None:
    """Downgrade schema."""
    _set_row_level_security("DISABLE")
