"""role of a modem in a laboratory pair

Лабораторная DAMA: в паре один модем — центр (DAMA hub), другой — станция (DAMA station).
Роли назначает преподаватель на схеме пары. У SCPC роли нет (NULL).

Revision ID: 0012
Revises: 0011
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("lab_pair_modems", sa.Column("role", sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column("lab_pair_modems", "role")
