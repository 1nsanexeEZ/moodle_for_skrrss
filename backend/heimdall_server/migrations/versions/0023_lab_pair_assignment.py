"""assignment of a practical-lesson pair (РМ № 1)

Частоты и адреса станций теперь задаёт преподаватель: план подставляет значения из пула, их можно
поправить для пары (services/r448tn_progress.PairAssignment). Старые пары — без задания: для них
действуют значения их частотного плана из пула.

Revision ID: 0023
Revises: 0022
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "lab_pairs",
        sa.Column("assignment", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("lab_pairs", "assignment")
