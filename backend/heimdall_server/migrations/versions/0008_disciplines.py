"""disciplines for tests and laboratory launches

Существующие тесты получают дисциплину СКРС (всё, что не модемы, в том числе демо-тест),
существующие запуски лабораторных — СКРРСС: до этой миграции других лабораторных не было.
Значения по умолчанию в server_default заполняют уже имеющиеся строки.

Revision ID: 0008
Revises: 0007
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tests",
        sa.Column("discipline", sa.String(length=20), server_default="skrs", nullable=False),
    )
    op.add_column(
        "lab_launches",
        sa.Column("discipline", sa.String(length=20), server_default="skrrss", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("lab_launches", "discipline")
    op.drop_column("tests", "discipline")
