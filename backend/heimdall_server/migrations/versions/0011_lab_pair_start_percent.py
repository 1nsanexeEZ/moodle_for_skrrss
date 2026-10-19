"""percent of a laboratory pair right after the launch

Если модемы не сбросили после прошлой группы, пара получает процент без работы. Процент
сразу после запуска сохраняется, чтобы кабинет показал это преподавателю.

Revision ID: 0011
Revises: 0010
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "lab_pairs",
        sa.Column("start_percent", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("lab_pairs", "start_percent")
