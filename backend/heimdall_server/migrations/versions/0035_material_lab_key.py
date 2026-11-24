"""material lab key

Методичка может относиться к рабочему месту (РМ № 1–3): обучающийся видит её прямо в задании РМ.
Без рабочего места методичка, как раньше, — общая по дисциплине.

Revision ID: 0035
Revises: 0034
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("materials", sa.Column("lab_key", sa.String(length=40), nullable=True))
    op.create_index(op.f("ix_materials_lab_key"), "materials", ["lab_key"])


def downgrade() -> None:
    op.drop_index(op.f("ix_materials_lab_key"), table_name="materials")
    op.drop_column("materials", "lab_key")
