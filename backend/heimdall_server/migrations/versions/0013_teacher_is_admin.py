"""administrator flag on teacher accounts

Администратор сохраняет и загружает резервную копию сервера и раздаёт права администратора.
Первый зарегистрированный аккаунт — администратор; на работающем сервере им становится самый
ранний аккаунт.

Revision ID: 0013
Revises: 0012
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "teacher",
        sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute("UPDATE teacher SET is_admin = true WHERE id = (SELECT MIN(id) FROM teacher)")


def downgrade() -> None:
    op.drop_column("teacher", "is_admin")
