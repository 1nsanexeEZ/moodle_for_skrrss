"""lab_pair_modems: компьютер, за которым обучающийся настраивает модем (РМ № 3)

Revision ID: 0025
Revises: 0024
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("lab_pair_modems", sa.Column("device_id", sa.String(length=100), nullable=True))
    op.add_column("lab_pair_modems", sa.Column("device_name", sa.String(length=100), nullable=True))


def downgrade() -> None:
    op.drop_column("lab_pair_modems", "device_name")
    op.drop_column("lab_pair_modems", "device_id")
