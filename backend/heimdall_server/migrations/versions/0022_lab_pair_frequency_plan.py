"""frequency plan of a practical-lesson pair (РМ № 1)

На общем сумматоре может работать несколько рабочих мест РМ № 1, поэтому у каждой пары свой
частотный план (services/r448tn_progress.station_plan). Старые пары — без плана: для них
действует план № 1, то есть прежние частоты задания.

Revision ID: 0022
Revises: 0021
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("lab_pairs", sa.Column("frequency_plan", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("lab_pairs", "frequency_plan")
