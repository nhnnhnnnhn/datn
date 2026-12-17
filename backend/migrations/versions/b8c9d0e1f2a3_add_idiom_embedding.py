"""add idioms.embedding (float32 vector for similar-meaning search)

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-12-13 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b8c9d0e1f2a3"
down_revision: str | Sequence[str] | None = "a7b8c9d0e1f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Binary, not JSON: the database runs with SQL_ASCII encoding.
    op.add_column("idioms", sa.Column("embedding", sa.LargeBinary(), nullable=True))
    op.add_column("idioms", sa.Column("embedding_model", sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column("idioms", "embedding_model")
    op.drop_column("idioms", "embedding")
