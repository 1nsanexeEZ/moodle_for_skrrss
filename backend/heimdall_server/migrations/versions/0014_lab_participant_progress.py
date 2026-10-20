"""progress of each student in a laboratory pair

Процент студента считается по проверкам его модемов (services/modem_checks.member_percent):
текущий и лучший за запуск — как у пары.

Revision ID: 0014
Revises: 0013
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for column in ("progress_percent", "best_percent"):
        op.add_column(
            "lab_participants",
            sa.Column(column, sa.Integer(), nullable=False, server_default="0"),
        )


def downgrade() -> None:
    op.drop_column("lab_participants", "best_percent")
    op.drop_column("lab_participants", "progress_percent")
