"""modem config read error kept apart from status

Модем может отдать состояние, но не успеть отдать тяжёлую страницу настроек (таблицу профилей
/cc3). Состояние тогда сохраняется, а ошибка чтения настроек пишется отдельно.

Revision ID: 0016
Revises: 0015
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("lab_modems", sa.Column("config_error", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("lab_modems", "config_error")
