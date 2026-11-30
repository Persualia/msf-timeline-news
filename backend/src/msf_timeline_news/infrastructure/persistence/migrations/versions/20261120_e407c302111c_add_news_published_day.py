"""add news published day

Revision ID: e407c302111c
Revises: a9fc56965066
Create Date: 2026-11-20 08:49:26.964850+00:00

"""

from collections.abc import Sequence
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e407c302111c"
down_revision: str | Sequence[str] | None = "a9fc56965066"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Frozen copy of the site's timezone: a migration must not change with the application code.
_SITE_TIMEZONE = ZoneInfo("Europe/Madrid")

_news = sa.table(
    "news",
    sa.column("id", sa.BigInteger()),
    sa.column("published_at", sa.DateTime(timezone=True)),
    sa.column("published_day", sa.SmallInteger()),
)


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("news", sa.Column("published_day", sa.SmallInteger(), nullable=True))
    # Backfilled in Python rather than with date/timezone SQL functions, which are not portable.
    connection = op.get_bind()
    rows = connection.execute(sa.select(_news.c.id, _news.c.published_at)).all()
    if rows:
        connection.execute(
            sa.update(_news)
            .where(_news.c.id == sa.bindparam("news_id"))
            .values(published_day=sa.bindparam("day")),
            [
                {"news_id": news_id, "day": published_at.astimezone(_SITE_TIMEZONE).day}
                for news_id, published_at in rows
            ],
        )
    op.alter_column("news", "published_day", existing_type=sa.SmallInteger(), nullable=False)
    op.create_index(
        "ix_news_published_month_day", "news", ["published_month", "published_day"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_news_published_month_day", table_name="news")
    op.drop_column("news", "published_day")
