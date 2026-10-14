"""multiple teacher accounts

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("uq_teacher_singleton"), "teacher", type_="unique")
    op.drop_constraint(op.f("ck_teacher_single_row"), "teacher", type_="check")
    op.drop_column("teacher", "singleton")


def downgrade() -> None:
    # Откат возможен, только если в БД остался один преподаватель.
    op.add_column(
        "teacher",
        sa.Column("singleton", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.create_check_constraint(op.f("ck_teacher_single_row"), "teacher", "singleton")
    op.create_unique_constraint(op.f("uq_teacher_singleton"), "teacher", ["singleton"])
