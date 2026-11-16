"""add news metadata and timeline read model

Revision ID: a9fc56965066
Revises: 8e93c5954245
Create Date: 2026-11-16 18:15:02.165808+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a9fc56965066"
down_revision: str | Sequence[str] | None = "8e93c5954245"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "authors",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_authors")),
        sa.UniqueConstraint("name", name=op.f("uq_authors_name")),
    )
    op.create_table(
        "tags",
        sa.Column("id", sa.Integer(), sa.Identity(always=False), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tags")),
        sa.UniqueConstraint("slug", name=op.f("uq_tags_slug")),
        sa.UniqueConstraint("url", name=op.f("uq_tags_url")),
    )
    op.create_table(
        "news_authors",
        sa.Column("news_id", sa.BigInteger(), nullable=False),
        sa.Column("author_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["author_id"], ["authors.id"], name=op.f("fk_news_authors_author_id_authors")
        ),
        sa.ForeignKeyConstraint(
            ["news_id"], ["news.id"], name=op.f("fk_news_authors_news_id_news"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("news_id", "author_id", name=op.f("pk_news_authors")),
    )
    op.create_index(op.f("ix_news_authors_author_id"), "news_authors", ["author_id"], unique=False)
    op.create_table(
        "news_related",
        sa.Column("news_id", sa.BigInteger(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.CheckConstraint(
            "source IN ('manual', 'automatic')", name=op.f("ck_news_related_source")
        ),
        sa.ForeignKeyConstraint(
            ["news_id"], ["news.id"], name=op.f("fk_news_related_news_id_news"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("news_id", "position", name=op.f("pk_news_related")),
    )
    op.create_index(op.f("ix_news_related_url"), "news_related", ["url"], unique=False)
    op.create_table(
        "news_tags",
        sa.Column("news_id", sa.BigInteger(), nullable=False),
        sa.Column("tag_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["news_id"], ["news.id"], name=op.f("fk_news_tags_news_id_news"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["tag_id"], ["tags.id"], name=op.f("fk_news_tags_tag_id_tags")),
        sa.PrimaryKeyConstraint("news_id", "tag_id", name=op.f("pk_news_tags")),
    )
    op.create_index(op.f("ix_news_tags_tag_id"), "news_tags", ["tag_id"], unique=False)
    op.add_column("news", sa.Column("subtitle", sa.Text(), nullable=True))
    op.add_column("news", sa.Column("published_year", sa.SmallInteger(), nullable=False))
    op.add_column("news", sa.Column("published_month", sa.SmallInteger(), nullable=False))
    op.add_column("news", sa.Column("search_text", sa.Text(), server_default="", nullable=False))
    op.drop_index(op.f("ix_news_published_at"), table_name="news")
    op.create_index("ix_news_published_at_url", "news", ["published_at", "url"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_news_published_at_url", table_name="news")
    op.create_index(op.f("ix_news_published_at"), "news", ["published_at"], unique=False)
    op.drop_column("news", "search_text")
    op.drop_column("news", "published_month")
    op.drop_column("news", "published_year")
    op.drop_column("news", "subtitle")
    op.drop_index(op.f("ix_news_tags_tag_id"), table_name="news_tags")
    op.drop_table("news_tags")
    op.drop_index(op.f("ix_news_related_url"), table_name="news_related")
    op.drop_table("news_related")
    op.drop_index(op.f("ix_news_authors_author_id"), table_name="news_authors")
    op.drop_table("news_authors")
    op.drop_table("tags")
    op.drop_table("authors")
